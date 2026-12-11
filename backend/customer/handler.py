import os
from shared.convert_menu import ddb_to_json
from boto3.dynamodb.conditions import Attr, Key
import boto3
import json
from botocore.exceptions import ClientError

# get env vars.
ARG_MENU_TABLE = os.environ["MENU_TABLE_NAME"]
MENU_HASH_KEY = os.environ["MENU_HASH_KEY"]
ARG_ORDERS_TABLE = os.environ["ORDER_TABLE_NAME"]
ARG_TENANTS_TABLE = os.environ["TENANT_TABLE_NAME"]
ARG_CART_TABLE = os.environ["CART_TABLE_NAME"]


# not required to assume aux role, so we can warm cache
SLUG_CACHE = {}
dynamodb = boto3.resource("dynamodb")


def resolve_slug(slug):
    if not slug:
        return None  # falsy value errors in python no result enum
    if slug in SLUG_CACHE:
        return SLUG_CACHE[slug]["tenantId"]
    try:
        table = dynamodb.Table(ARG_TENANTS_TABLE)
        response = table.query(
            IndexName="bySlug",
            KeyConditionExpression="slug = :s",
            ExpressionAttributeValues={":s": slug},
            Limit=1,
        )
        items = response.get("Items")
        if items:
            tenant = items[0]
            SLUG_CACHE[slug] = tenant
            return tenant["tenantId"]
    except ClientError as e:
        print(f"Error querying tenant slug: {e}")


def lambda_handler(event, context):
    http_method = event.get("requestContext", {}).get("http", {}).get("method")
    raw_path = event.get("rawPath")
    path_parameters = event.get("pathParameters") or {}
    query_parameters = event.get("queryStringParameters") or {}
    http_headers = {k.lower(): v for k, v in event.get("headers", {}).items()}

    # retrieve tenant_id
    tenant_slug = http_headers.get("x-tenant-slug")
    tenant_id = resolve_slug(tenant_slug)

    if not tenant_id:
        return {
            "statusCode": 401,
            "body": json.dumps(
                {"error": "Unauthorized: Failed to resolve tenant_slug"}
            ),
        }

    # ==========================================
    # ROUTER LOGIC
    # ==========================================
    try:
        # NOTE: no auxillary role to assume. customer lambda role is
        # already equipped with unscoped permissions as needed.
        # WARN: unscoped permissions require application level verification for some paths.
        # (e.g. JWT/bearer token/signed url)

        # ==========================================
        # FETCH STOREFRONT DATA
        # ==========================================
        if http_method == "GET" and raw_path == "/api/customer/storefront":
            menu = dynamodb.Table(ARG_MENU_TABLE)
            response = menu.query(
                KeyConditionExpression=Key(MENU_HASH_KEY).eq(tenant_id),
                FilterExpression=Attr("expiresAt").not_exists(),
            )
            menu = ddb_to_json(response["Items"])
            tenant_details = SLUG_CACHE[tenant_slug]
            return {
                "statusCode": 200,
                "body": json.dumps(
                    {
                        "tenant_id": tenant_id,
                        "tenant_slug": tenant_slug,
                        "tenant_details": tenant_details,
                        "menu": menu["menu"],
                    }
                ),
            }
        # ==========================================
        # CART MANAGEMENT (manage_cart.py)
        # ==========================================
        elif http_method == "POST" and raw_path == "/api/customer/cart":
            return {
                "statusCode": 501,
                "body": json.dumps(
                    {
                        "message": "Creates a new cart item in the carts table with a 128-bit random cartId (acting as a capability token) and 14-day TTL."
                    }
                ),
            }

        elif http_method == "GET" and raw_path.startswith("/api/customer/cart/"):
            return {
                "statusCode": 501,
                "body": json.dumps(
                    {
                        "message": "Gets a specific cart by tenantId and cartId. Re-prices items server-side against the menu table before returning."
                    }
                ),
            }

        elif http_method == "PUT" and raw_path.startswith("/api/customer/cart/"):
            return {
                "statusCode": 501,
                "body": json.dumps(
                    {
                        "message": "Updates cart attributes conditionally on version. Sets remindDate if an email is added for the first time."
                    }
                ),
            }
        elif http_method == "POST" and raw_path == "/api/customer/cart/unsubscribe":
            return {
                "statusCode": 501,
                "body": json.dumps(
                    {
                        "message": "Clears reminderStage and removes the cart item from the 'byReminderStage' GSI based on email/cart capability token."
                    }
                ),
            }
        # ==========================================
        # CREATE ORDERS (manage_orders.py)
        # ==========================================
        elif http_method == "POST" and raw_path == "/api/customer/orders":
            # order state transition.
            return {
                "statusCode": 501,
                "body": json.dumps(
                    {
                        "message": "Uses TransactWriteItems to insert the order into the orders table (attribute_not_exists check) and delete the source cart. Re-prices server-side."
                    }
                ),
            }
        elif http_method == "GET" and raw_path.startswith("/api/customer/orders/"):
            # view order details, no state transition.
            # order payment link available, payment takes place thorugh stripe.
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
