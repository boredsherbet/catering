import json
import re
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

# setting name and validation regex if needed.
ALLOWED_SETTINGS = {
    "business_name": {"type": str, "regex": None},
    "timezone": {"type": str, "regex": None},
    "leadTimeHours": {"type": (int, float), "regex": None},
    "cancellationCutoffHours": {"type": (int, float), "regex": None},
    "slug": {"type": str, "regex": r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$"},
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
    "delivery_fee_percent": {"type": int, "regex": None},
}


def handle_get_settings(table, tenant_id):
    """
    Reads the tenant's item from the tenants table for all available settings of the restaurant.
    Owner-scoped role permits reading all attributes on their own item.
    """
    try:
        response = table.get_item(Key={"tenantId": tenant_id})
        item = response.get("Item")
        if not item:
            return {
                "statusCode": 404,
                "body": json.dumps({"error": "Tenant settings not found"}),
            }
        return {
            "statusCode": 200,
            "body": json.dumps(item),
        }
    except ClientError as e:
        return {
            "statusCode": 500,
            "body": json.dumps({"error": f"Failed to Retrieve Settings: {e}"}),
        }


def handle_publish_settings(table, tenant_id, body):
    """
    Receives updated tenant settings, validates fields and slug uniqueness,
    and writes them back to DDB using a single-pass update builder.
    """

    def check_slug(table, slug):
        response = table.query(
            IndexName="bySlug",
            KeyConditionExpression=Key("slug").eq(slug),
        )
        return len(response.get("Items")) == 0

    raw_settings = body.get("updated_tenant_settings", {})
    is_new_slug = body.get("is_new_slug", False)

    if not raw_settings:
        return {
            "statusCode": 400,
            "body": json.dumps({"error": "No settings provided for update"}),
        }

    update_parts = []
    expression_attribute_names = {}
    expression_attribute_values = {}

    # check updates.
    for idx, (key, value) in enumerate(raw_settings.items()):
        # ensures keys entered in expression are in the allowlist,
        # and removes none values
        if value is None or key not in ALLOWED_SETTINGS:
            continue

        rule = ALLOWED_SETTINGS[key]

        # correct type?
        if not isinstance(value, rule["type"]):
            return {
                "statusCode": 400,
                "body": json.dumps({"error": f"Invalid type for setting: {key}"}),
            }

        # is the value valid?
        if (
            rule["regex"]
            and isinstance(value, str)
            and not re.match(rule["regex"], value)
        ):
            return {
                "statusCode": 400,
                "body": json.dumps({"error": f"Invalid format for setting: {key}"}),
            }

        # is the slug unique?
        if key == "slug" and is_new_slug:
            try:
                if not check_slug(table, value):
                    return {
                        "statusCode": 409,
                        "body": json.dumps(
                            {"error": "Slug is already in use by you or another user."}
                        ),
                    }
            except ClientError as e:
                return {
                    "statusCode": 500,
                    "body": json.dumps(
                        {"error": f"Failed to verify slug uniqueness: {e}"}
                    ),
                }

        # format for update_expression
        val_key = f":val{idx}"
        name_key = f"#attr{idx}"

        update_parts.append(f"{name_key} = {val_key}")
        expression_attribute_names[name_key] = key
        expression_attribute_values[val_key] = value

    if not update_parts:
        return {
            "statusCode": 400,
            "body": json.dumps({"error": "No valid settings provided for update"}),
        }

    update_expression = "SET " + ", ".join(update_parts)

    try:
        table.update_item(
            Key={"tenantId": tenant_id},
            UpdateExpression=update_expression,
            ExpressionAttributeNames=expression_attribute_names,
            ExpressionAttributeValues=expression_attribute_values,
            ConditionExpression="attribute_exists(tenantId)",
        )
        return {
            "statusCode": 200,
            "body": json.dumps({"message": "Settings updated successfully"}),
        }
    except ClientError as e:
        return {
            "statusCode": 500,
            "body": json.dumps({"error": f"Failed to update settings: {e}"}),
        }
