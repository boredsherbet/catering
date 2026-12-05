import os
import json
from owner import manage_menu
from owner.manage_menu import handle_publish_menu
from shared.fetch_db_role import get_tenant_dynamodb
from botocore.exceptions import ClientError
from manage_menu import handle_get_menu, handle_publish_menu

# get env vars.
TENANT_ROLE_ARN = os.environ.get("TENANT_ROLE_ARN")
MENU_TABLE = os.environ.get("MENU_TABLE_NAME")
ORDERS_TABLE = os.environ.get("ORDERS_TABLE_NAME")
TENANTS_TABLE = os.environ.get("TENANTS_TABLE_NAME")


def lambda_handler(event, context):
    http_method = event.get("requestContext", {}).get("http", {}).get("method")
    raw_path = event.get("rawPath")
    path_parameters = event.get("pathParameters") or {}
    query_parameters = event.get("queryStringParameters") or {}

    # Extract tenant ID from verified JWT claims
    tenant_id = (
        event.get("requestContext", {})
        .get("authorizer", {})
        .get("jwt", {})
        .get("claims", {})
        .get("custom:tenant_id")
    )

    if not tenant_id:
        return {
            "statusCode": 401,
            "body": json.dumps({"error": "Unauthorized: Missing tenant ID"}),
        }
    # ensure all the tables are in existence
    if not TENANT_ROLE_ARN or not MENU_TABLE or not TENANTS_TABLE or not ORDERS_TABLE:
        return {
            "statusCode": 500,
            "body": json.dumps(
                {
                    "error": "Server misconfiguration: Missing required environment variables"
                }
            ),
        }

    try:
        # Get isolated DDB resource via STS AssumeRole & session tags
        dynamodb = get_tenant_dynamodb(tenant_id, TENANT_ROLE_ARN)

        # ==========================================
        # MENU MANAGEMENT (manage_menu.py)
        # ==========================================
        if http_method == "GET" and raw_path == "/owner/menu":
            table = dynamodb.Table(MENU_TABLE)
            return handle_get_menu(table, tenant_id)

        elif http_method == "POST" and raw_path == "/owner/menu":
            table = dynamodb.Table(MENU_TABLE)
            body = json.loads(event.get("body", "{}"))
            return handle_publish_menu(table, tenant_id, body)

        # ==========================================
        # SETTINGS MANAGEMENT (manage_settings.py)
        # ==========================================
        elif http_method == "GET" and raw_path == "/owner/settings":
            table = dynamodb.Table(TENANTS_TABLE)
            return handle_get_settings(table, tenant_id)

        elif http_method == "PATCH" and raw_path == "/owner/settings":
            table = dynamodb.Table(TENANTS_TABLE)
            body = json.loads(event.get("body", "{}"))
            return handle_publish_settings(table, tenant_id, body)

        # ==========================================
        # ORDERS MANAGEMENT (manage_orders.py)
        # ==========================================
        elif http_method == "GET" and raw_path == "/owner/orders":
            return {
                "statusCode": 501,
                "body": json.dumps(
                    {
                        "message": "This route is not implemented yet, it will list restaurant orders filtered by status using the order indexes."
                    }
                ),
            }

        elif (
            http_method == "GET"
            and raw_path.startswith("/owner/orders/")
            and "orderId" in path_parameters
        ):
            return {
                "statusCode": 501,
                "body": json.dumps(
                    {
                        "message": "This route is not implemented yet, it will fetch detailed information for a specific order ID."
                    }
                ),
            }

        elif (
            http_method == "PATCH"
            and raw_path.startswith("/owner/orders/")
            and "orderId" in path_parameters
        ):
            return {
                "statusCode": 501,
                "body": json.dumps(
                    {
                        "message": "This route is not implemented yet, it will update order statuses such as accepting, refusing, marking ready, or fulfilling orders."
                    }
                ),
            }

        return {"statusCode": 404, "body": json.dumps({"error": "Route not found"})}

    except ClientError as e:
        print(f"DynamoDB / STS error: {e}")
        return {
            "statusCode": 500,
            "body": json.dumps({"error": "Internal Server Error"}),
        }
