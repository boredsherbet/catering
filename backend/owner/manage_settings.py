import re

from botocore.exceptions import ClientError

from shared.errors import ApiError
from shared.resolve_slug import resolve_slug
from shared.responses import json_response

# setting name and validation regex if needed.
EDITABLE_SETTINGS = {
    "business_name": {"type": str, "regex": None},
    "timezone": {"type": str, "regex": None},
    "leadTimeHours": {"type": (int, float), "regex": None},
    "cancellationCutoffHours": {"type": (int, float), "regex": None},
    # Lowercase alphanumerics/hyphens only, 1 or 2-50 chars, never a leading
    # or trailing hyphen. Uppercase input is normalized below, not rejected.
    "slug": {"type": str, "regex": r"^[a-z0-9](?:[a-z0-9-]{0,48}[a-z0-9])?$"},
    "minimumOrderAmount": {"type": (int, float), "regex": None},
    "contactEmail": {
        "type": str,
        "regex": r"^[\w\.-]+@[\w\.-]+\.\w+$",
    },
    "site_logo_url": {"type": str, "regex": None},
    "site_color": {
        "type": str,
        "regex": r"^#([A-Fa-f0-9]{6}|[A-Fa-f0-9]{3})$",
    },
    "site_secondary_color": {
        "type": str,
        "regex": r"^#([A-Fa-f0-9]{6}|[A-Fa-f0-9]{3})$",
    },
    "pickup_hours": {"type": str, "regex": None},
    "delivery_available": {"type": bool, "regex": None},
}

# Slugs already claimed by platform-owned names: www = marketing and
# app/portal/live = owner portal (infra/env/dev/cloudfront.tf); auth =
# Cognito hosted UI domain (infra/env/dev/cognito.tf). A tenant slug can
# never be one of these.
RESERVED_SLUGS = {"app", "portal", "www", "auth", "live", "dev"}


def handle_get_settings(table, tenant_id):
    """
    Reads the tenant's item from the tenants table for all available settings of the restaurant.
    Owner-scoped role permits reading all attributes on their own item.
    """
    # A ClientError here is DynamoDB failing, not a validation outcome: let it
    # propagate so to_response() classifies it (403 / 429 / 500).
    response = table.get_item(Key={"tenantId": tenant_id})
    item = response.get("Item")
    if not item:
        raise ApiError(404, "Tenant settings not found", "tenant_not_found")
    return json_response(200, item)


def handle_publish_settings(table, tenant_id, body):
    """
    Receives updated tenant settings, validates fields and slug uniqueness,
    and writes them back to DDB using a single-pass update builder.
    """

    raw_settings = body.get("updated_tenant_settings", {})

    if not raw_settings:
        raise ApiError(400, "No settings provided for update", "no_settings_provided")

    update_parts = []
    expression_attribute_names = {}
    expression_attribute_values = {}

    # check updates.
    for idx, (key, value) in enumerate(raw_settings.items()):
        # ensures keys entered in expression are in the allowlist,
        # and removes none values
        if value is None or key not in EDITABLE_SETTINGS:
            continue

        rule = EDITABLE_SETTINGS[key]

        # correct type?
        allowed_types = (
            rule["type"] if isinstance(rule["type"], tuple) else (rule["type"],)
        )
        if isinstance(value, bool) and bool not in allowed_types:
            raise ApiError(
                400, f"Invalid type for setting: {key}", "invalid_setting_type"
            )
        if not isinstance(value, rule["type"]):
            raise ApiError(
                400, f"Invalid type for setting: {key}", "invalid_setting_type"
            )

        # Slugs are stored lowercase-only. Normalize casing before the
        # regex/reserved/uniqueness checks so "MyCafe" and "mycafe" coincide.
        # (Type check above guarantees str for slug.)
        if key == "slug":
            value = value.lower()

        # is the value valid?
        if (
            rule["regex"]
            and isinstance(value, str)
            and not re.fullmatch(rule["regex"], value)
        ):
            raise ApiError(
                400, f"Invalid format for setting: {key}", "invalid_setting_format"
            )

        # is the slug reserved by the platform (app/www/portal/live/auth)?
        if key == "slug" and value in RESERVED_SLUGS:
            raise ApiError(400, "Slug is reserved and cannot be used", "slug_reserved")

        # is the slug unique?
        # WARN: check-then-write is still racy: two simultaneous claims can
        # both pass this check, and one then silently overwrites the other.
        # TODO: true uniqueness needs a shared slug-claim item (e.g.
        # slug#<slug>) written transactionally with attribute_not_exists.
        # Deferred for now.
        if key == "slug":
            existing = resolve_slug(value, use_cache=False)
            if existing and existing["tenantId"] != tenant_id:
                raise ApiError(
                    409,
                    "Slug is already in use by you or another user.",
                    "slug_taken",
                )

        # format for update_expression
        val_key = f":val{idx}"
        name_key = f"#attr{idx}"

        update_parts.append(f"{name_key} = {val_key}")
        expression_attribute_names[name_key] = key
        expression_attribute_values[val_key] = value

    if not update_parts:
        raise ApiError(
            400, "No valid settings provided for update", "no_valid_settings"
        )

    update_expression = "SET " + ", ".join(update_parts)

    try:
        table.update_item(
            Key={"tenantId": tenant_id},
            UpdateExpression=update_expression,
            ExpressionAttributeNames=expression_attribute_names,
            ExpressionAttributeValues=expression_attribute_values,
            ConditionExpression="attribute_exists(tenantId)",
        )
        return json_response(200, {"message": "Settings updated successfully"})
    except ClientError as e:
        # attribute_exists(tenantId) condition failed -> no such tenant.
        if e.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            raise ApiError(404, "Tenant settings not found", "tenant_not_found") from e
        # Anything else is DynamoDB's failure, not a validation outcome:
        # propagate so to_response() classifies it (403 / 429 / 500).
        raise
