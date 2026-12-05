import os
import json
from owner import manage_menu
from owner.manage_menu import handle_publish_menu
from shared.fetch_db_role import get_tenant_dynamodb
from botocore.exceptions import ClientError

# get env vars.
TENANT_ROLE_ARN = os.environ.get("TENANT_ROLE_ARN")
MENU_TABLE = os.environ.get("MENU_TABLE_NAME")
ORDERS_TABLE = os.environ.get("ORDERS_TABLE_NAME")
TENANTS_TABLE = os.environ.get("TENANTS_TABLE_NAME")
CART_TABLE = os.environ.get("CART_TABLE_NAME")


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
    # ensure all the tables necessray are available via env.
    if (
        not TENANT_ROLE_ARN
        or not MENU_TABLE
        or not TENANTS_TABLE
        or not ORDERS_TABLE
        or not CART_TABLE
    ):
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

        if http_method == "GET" and raw_path == "/storefront":
            return {
                "statusCode": 200,
                "body": json.dumps(
                    {
                        "message": "Queries tenants GSI 'bySlug' for tenantId and public config, then queries menu table. Returns tenant metadata and active menu categories/items."
                    }
                ),
            }

        # ==========================================
        # CART MANAGEMENT (manage_cart.py)
        # ==========================================
        elif http_method == "POST" and raw_path == "/cart":
            return {
                "statusCode": 501,
                "body": json.dumps(
                    {
                        "message": "Creates a new cart item in the carts table with a 128-bit random cartId (acting as a capability token) and 14-day TTL."
                    }
                ),
            }

        elif http_method == "GET" and raw_path.startswith("/cart/"):
            return {
                "statusCode": 501,
                "body": json.dumps(
                    {
                        "message": "Gets a specific cart by tenantId and cartId. Re-prices items server-side against the menu table before returning."
                    }
                ),
            }

        elif http_method == "PUT" and raw_path.startswith("/cart/"):
            return {
                "statusCode": 501,
                "body": json.dumps(
                    {
                        "message": "Updates cart attributes conditionally on version. Sets remindDate if an email is added for the first time."
                    }
                ),
            }
        elif http_method == "POST" and raw_path == "/cart/unsubscribe":
            return {
                "statusCode": 501,
                "body": json.dumps(
                    {
                        "message": "Clears reminderStage and removes the cart item from the 'byReminderStage' GSI based on email/cart capability token."
                    }
                ),
            }
        # ==========================================
        # ORDER MANAGEMENT (manage_orders.py)
        # ==========================================
        elif http_method == "POST" and raw_path == "/orders":
            return {
                "statusCode": 501,
                "body": json.dumps(
                    {
                        "message": "Uses TransactWriteItems to insert the order into the orders table (attribute_not_exists check) and delete the source cart. Re-prices server-side."
                    }
                ),
            }

        elif http_method == "GET" and raw_path.startswith("/orders/"):
            return {
                "statusCode": 501,
                "body": json.dumps(
                    {
                        "message": "Retrieves order status, lines, and totals for customer confirmation or edit/cancel links."
                    }
                ),
            }

    except ClientError as e:
        print(f"DynamoDB / STS error: {e}")
        return {
            "statusCode": 500,
            "body": json.dumps({"error": "Internal Server Error"}),
        }
