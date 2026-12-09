import json
import time
from shared.convert_menu import ddb_to_json
from boto3.dynamodb.conditions import Attr, Key


def handle_get_menu(table, tenant_id):
    """
    Queries the flat DDB menu table and structures it into a nested
    tree (Categories -> Items -> Modifiers) for the React frontend,
    stripping out archived items.
    """
    response = table.query(
        KeyConditionExpression=Key("tenantId").eq(tenant_id),
        FilterExpression=Attr("expiresAt").not_exists(),
    )
    result = ddb_to_json(response["Items"])

    return {
        "statusCode": 200,
        "body": {
            "categories": result["menu"],
            "modifiers": result["modifiers"],
        },  # Placeholder for structured tree
    }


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
                "PK": tenant_id,
                "SK": f"{item_type}#{entity_id}",
                "name": update.get("name"),
            }

            if update.get("delete") == "true":
                # if item is deleted, then no reason to maintain any data on it.
                item["expiresAt"] = int(time.time()) + 600
            elif item_type == "CAT":
                item["sortOrder"] = update.get("sortOrder")
            elif item_type == "GMOD":
                item.update(
                    {
                        "minSelect": update.get("minSelect"),
                        "maxSelect": update.get("maxSelect"),
                        "optionshash": update.get("optionshash"),
                        "options": update.get("options", []),
                    }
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
            batch.put_item(Item=item)
    return {
        "statusCode": 200,
        "body": json.dumps({"message": "Changes successfully published"}),
    }
