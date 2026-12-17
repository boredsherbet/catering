import hashlib
import os
import time

from boto3.dynamodb.conditions import Attr, Key

from shared.convert_menu import ddb_to_json
from shared.responses import json_response

# key attribute names of the menu table. edit environment in infra/env/dev/lambda_declare.tf
MENU_HASH_KEY = os.environ["MENU_HASH_KEY"]
MENU_RANGE_KEY = os.environ["MENU_RANGE_KEY"]

# grace period before DynamoDB TTL actually removes a deleted item
MENU_DELETE_GRACE_SECONDS = 600


def compute_hash(*fields):
    """
    SHA-256 of the given field values joined by spaces. Hashes are always
    recomputed on publish; any hash sent by the client is ignored.
    """
    return hashlib.sha256(" ".join(str(f) for f in fields).encode()).hexdigest()


def handle_get_menu(table, tenant_id):
    """
    Queries the flat DDB menu table and structures it into a nested
    tree (Categories -> Items -> Modifiers) for the React frontend,
    excluding items marked for TTL deletion (expiresAt present).
    """
    response = table.query(
        KeyConditionExpression=Key(MENU_HASH_KEY).eq(tenant_id),
        FilterExpression=Attr("expiresAt").not_exists(),
    )
    result = ddb_to_json(response["Items"])

    return json_response(
        200,
        {
            "categories": result["menu"],
            "modifiers": result["modifiers"],
        },
    )


def handle_publish_menu(table, tenant_id, updates):
    """
    Accepts a list of changed elements from frontend.
    Processes these updated elements into batched writes.
    """
    with table.batch_writer() as batch:
        for update in updates:
            item_type = update.get("type")
            entity_id = update.get("id")
            item = {
                MENU_HASH_KEY: tenant_id,
                MENU_RANGE_KEY: f"{item_type}#{entity_id}",
                "name": update.get("name"),
            }

            if update.get("delete") is True:
                # tombstone: expiresAt hides it from reads immediately; DynamoDB TTL deletes it later
                item["expiresAt"] = int(time.time()) + MENU_DELETE_GRACE_SECONDS
            elif item_type == "CAT":
                item["sortOrder"] = update.get("sortOrder")
            elif item_type == "GMOD":
                item.update(
                    {
                        "minSelect": update.get("minSelect"),
                        "maxSelect": update.get("maxSelect"),
                        "options": update.get("options", []),
                    }
                )
                item["optionshash"] = compute_hash(
                    item["name"], item["minSelect"], item["maxSelect"], item["options"]
                )
            elif item_type == "ITEM":
                item.update(
                    {
                        "categoryId": update.get("categoryId"),
                        "description": update.get("description"),
                        "priceCents": update.get("priceCents"),
                        "imageUrl": update.get("imageUrl"),
                        "available": update.get("available"),
                        "modSetIds": update.get("modSetIds", []),
                    }
                )
                if update.get("dietary"):
                    # boto3 requires a set for this not a list, since
                    item["dietary"] = set(update.get("dietary"))
                item["itemhash"] = compute_hash(
                    item["name"],
                    item["categoryId"],
                    item["description"],
                    item["priceCents"],
                    item["imageUrl"],
                    item["available"],
                    sorted(item.get("dietary", [])),
                    item["modSetIds"],
                )
            batch.put_item(Item=item)
    return json_response(200, {"message": "Changes successfully published"})
