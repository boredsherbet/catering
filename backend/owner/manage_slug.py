import os

from botocore.exceptions import BotoCoreError, ClientError

from shared.errors import ApiError
from shared.fetch_db_role import get_tenant_dynamodb

# env vars injected into the owner lambda; read in slug_change so importing
# this module does not require them (edit infra/env/dev/lambda_declare.tf).

# slug_claim table shape: hash key slug, item {slug, tenantId}.
SLUG_CLAIM_KEY = "slug"
SLUG_CLAIM_TENANT_ATTR = "tenantId"


def slug_change(old_slug, new_slug, event):
    """
    Moves the tenant's slug claim from old_slug to new_slug and updates the
    tenant row's slug in one DynamoDB transaction: delete the old claim only
    if this tenant owns it, put the new claim only if it is unclaimed, and
    update the tenant row only if it still exists.

    Returns None; the caller owns the HTTP response.
    """
    # Verified identity only: never a body, query string, or client header.
    tenant_id = (
        event.get("requestContext", {})
        .get("authorizer", {})
        .get("jwt", {})
        .get("claims", {})
        .get("custom:tenant_id")
    )
    if not tenant_id:
        raise ApiError(401, "Unauthorized: Missing tenant ID", "missing_tenant_claim")

    # Nothing to move (same slug). The caller validates new_slug; the guard
    # below only rejects a falsy value defensively.
    if old_slug == new_slug:
        return

    if not new_slug:
        raise ApiError(400, "No slug provided for update", "missing_slug")

    role_arn = os.environ.get("SLUG_CLAIM_ROLE_ARN")
    table_name = os.environ.get("SLUG_CLAIM_TABLE_NAME")
    tenant_table_name = os.environ.get("TENANT_TABLE_NAME")
    session_tag_key = os.environ.get("SESSION_TAG_KEY")
    if not role_arn or not table_name or not tenant_table_name or not session_tag_key:
        raise ValueError(
            "SLUG_CLAIM_ROLE_ARN, SLUG_CLAIM_TABLE_NAME, TENANT_TABLE_NAME, "
            "and SESSION_TAG_KEY must be specified"
        )

    transact_items = []

    # create query to delete old slug if it exists
    old_index = None
    if old_slug:
        old_index = len(transact_items)
        transact_items.append(
            {
                "Delete": {
                    "TableName": table_name,
                    "Key": {SLUG_CLAIM_KEY: old_slug},
                    "ConditionExpression": f"{SLUG_CLAIM_TENANT_ATTR} = :tenant_id",
                    "ExpressionAttributeValues": {":tenant_id": tenant_id},
                }
            }
        )

    # create query to put new slug if it doesn't exist
    put_index = len(transact_items)
    transact_items.append(
        {
            "Put": {
                "TableName": table_name,
                "Item": {SLUG_CLAIM_KEY: new_slug, SLUG_CLAIM_TENANT_ATTR: tenant_id},
                "ConditionExpression": f"attribute_not_exists({SLUG_CLAIM_KEY})",
            }
        }
    )

    # update the tenant row's slug atomically with the claim move so the two
    # tables can never disagree after a partial failure.
    tenant_index = len(transact_items)
    transact_items.append(
        {
            "Update": {
                "TableName": tenant_table_name,
                "Key": {"tenantId": tenant_id},
                "UpdateExpression": "SET #slug = :new_slug",
                "ConditionExpression": "attribute_exists(tenantId)",
                "ExpressionAttributeNames": {"#slug": "slug"},
                "ExpressionAttributeValues": {":new_slug": new_slug},
            }
        }
    )

    try:
        # get the slug claim role
        ddb = get_tenant_dynamodb(tenant_id, session_tag_key, role_arn=role_arn)
        # TransactItems order, hence old_index/put_index/tenant_index above.
        ddb.meta.client.transact_write_items(TransactItems=transact_items)
    except ApiError:
        # bubbles from get_tenant_dynamodb
        raise
    except ClientError as e:
        if e.response.get("Error", {}).get("Code") == "TransactionCanceledException":
            reasons = e.response.get("CancellationReasons") or []
            old_failed = (
                old_index is not None
                and old_index < len(reasons)
                and reasons[old_index].get("Code") == "ConditionalCheckFailed"
            )
            put_failed = (
                put_index < len(reasons)
                and reasons[put_index].get("Code") == "ConditionalCheckFailed"
            )
            tenant_failed = (
                tenant_index < len(reasons)
                and reasons[tenant_index].get("Code") == "ConditionalCheckFailed"
            )
            # Old claim not owned by this tenant -> tenancy denial, not conflict.
            if old_failed:
                raise ApiError(
                    403,
                    "Slug update failed: current slug is not owned by this tenant",
                    "slug_claim_mismatch",
                ) from e
            # New slug already claimed -> the client should pick another.
            if put_failed:
                raise ApiError(
                    409,
                    "Slug is already in use by you or another user.",
                    "slug_taken",
                ) from e
            # Tenant row no longer exists -> nothing to attach the slug to.
            if tenant_failed:
                raise ApiError(
                    404, "Tenant settings not found", "tenant_not_found"
                ) from e
            raise ApiError(500, "Slug update failed", "slug_update_failed") from e
        raise ApiError(500, "Slug update failed", "slug_update_failed") from e
    except BotoCoreError as e:
        # DDB error.
        raise ApiError(500, "Slug update failed", "slug_update_failed") from e
