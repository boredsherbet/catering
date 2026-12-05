import json


def handle_get_menu(table, tenant_id):
    """
    Queries the Tenant table for all the available settings of the restaurant.
    Owner scoped manage_settings provides additional information not available
    publically (e.g. stripeAccountId
    """
    # TODO: table.query(KeyConditionExpression="tenantId = :tid", ExpressionAttributeValues={":tid": tenant_id})
    # TODO: Loop through items, group categories, attach items/mods, skip archived = True

    return {
        "statusCode": 200,
        "body": json.dumps({"categories": []}),  # Placeholder for structured tree
    }


def handle_publish_menu(table, tenant_id, body):
    """
    Receives the nested/draft payload from React, diffs or upserts items,
    and writes them back out to DDB with the proper SK prefixes (CAT#, ITEM#, MOD#).
    """
    # TODO: Parse incoming payload, issue BatchWriteItem or loop PutItem/Delete

    return {
        "statusCode": 200,
        "body": json.dumps({"message": "Menu successfully published"}),
    }
