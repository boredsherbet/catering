import os

from boto3.dynamodb.conditions import Attr, Key

from shared.convert_menu import ddb_to_json
from shared.responses import json_response

# key attribute name of the menu table. edit environment in infra/env/dev/lambda_declare.tf
MENU_HASH_KEY = os.environ["MENU_HASH_KEY"]


def handle_get_storefront(menu_table, tenant_id, tenant_slug, tenant_details):
    """
    Queries the tenant's menu, excluding items marked for TTL deletion, and
    returns it together with the public tenant details already resolved from
    the slug cache by the caller (see customer/handler.py).
    """
    # TODO: DDB paginates at 1MB automatically. need to deal with that.
    response = menu_table.query(
        KeyConditionExpression=Key(MENU_HASH_KEY).eq(tenant_id),
        FilterExpression=Attr("expiresAt").not_exists(),
    )

    menu = ddb_to_json(response["Items"])

    return json_response(
        200,
        {
            "tenant_id": tenant_id,
            "tenant_slug": tenant_slug,
            "tenant_details": tenant_details,
            "menu": menu["menu"],
        },
    )
