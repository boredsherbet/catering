import os
import time

import boto3

# TODO(iam): the owner lambda's execution role needs dynamodb:Query on the
# tenants table's bySlug index. This shared lookup uses the base boto3
# resource, so the owner path will 403 until that grant exists.

TENANT_TABLE_NAME = os.environ["TENANT_TABLE_NAME"]

# not required to assume aux role, so we can warm cache
# Cache entries expire 24h after being stored (checked lazily on access);
# a slug change or row deletion is therefore visible within a day at most,
# plus any bySlug GSI eventually-consistent lag on the requery.
SLUG_CACHE_TTL_SECONDS = 24 * 60 * 60
# slug -> {"tenant": <tenant item>, "expires_at": <epoch seconds>}
SLUG_CACHE = {}
dynamodb = boto3.resource("dynamodb")


def resolve_slug(
    slug, *, use_cache=True
):  # force explicit use_cache=True in function argument.
    """
    Resolves a storefront slug to its tenant item via the bySlug GSI, with a
    24h warm cache in front.

    Returns the projected tenant item (a dict), or None when ``slug`` is falsy
    (no lookup is attempted) or when the lookup ran and found nothing. A
    lookup that could not be performed raises the underlying botocore error
    (ClientError / BotoCoreError) rather than being re-wrapped, so the caller
    can never mistake "I could not check" for "it is not there".

    use_cache=False skips reading the cache (forcing a fresh GSI query) but
    still writes a freshly found item into the cache.
    """
    if not slug:
        return None  # no slug to query; treat as not found
    if use_cache:
        cached = SLUG_CACHE.get(slug)
        if cached is not None:
            if cached["expires_at"] > time.time():
                return cached["tenant"]
            del SLUG_CACHE[slug]  # expired; fall through and requery

    table = dynamodb.Table(TENANT_TABLE_NAME)
    response = table.query(
        IndexName="bySlug",
        KeyConditionExpression="slug = :s",
        ExpressionAttributeValues={":s": slug},
        Limit=1,
    )

    items = response.get("Items")
    if not items:
        return None
    tenant = items[0]
    SLUG_CACHE[slug] = {
        "tenant": tenant,
        "expires_at": int(time.time()) + SLUG_CACHE_TTL_SECONDS,
    }
    return tenant
