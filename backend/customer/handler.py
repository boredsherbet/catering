import logging
import os

import boto3

from customer.manage_storefront import handle_get_storefront
from shared.errors import ApiError, to_response
from shared.resolve_slug import resolve_slug

# get env vars.
ARG_MENU_TABLE = os.environ["MENU_TABLE_NAME"]
ARG_ORDERS_TABLE = os.environ["ORDER_TABLE_NAME"]
ARG_CART_TABLE = os.environ["CART_TABLE_NAME"]

logger = logging.getLogger(__name__)

dynamodb = boto3.resource("dynamodb")


def lambda_handler(event, context):
    request_id = event.get("requestContext", {}).get("requestId")
    http_method = event.get("requestContext", {}).get("http", {}).get("method")
    raw_path = event.get("rawPath")
    path_parameters = event.get("pathParameters") or {}  # noqa: F841
    query_parameters = event.get("queryStringParameters") or {}  # noqa: F841
    http_headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    tenant_slug = http_headers.get("x-tenant-slug")

    # Initialised so the except block below can always reference it, even if
    # the exception was raised while resolving the slug.
    tenant_id = None

    # ==========================================
    # ROUTER LOGIC
    # ==========================================
    try:
        # Tenant resolution lives inside the guarded block: a lookup failure
        # raises out of resolve_slug and is translated by the handler below.
        tenant = resolve_slug(tenant_slug)
        if not tenant:
            raise ApiError(404, "Unknown storefront", "unknown_tenant")
        tenant_id = tenant["tenantId"]

        # NOTE: no auxillary role to assume. customer lambda role is
        # already equipped with unscoped permissions as needed.
        # WARN: unscoped permissions require application level verification for some paths.
        # (e.g. JWT/bearer token/signed url)

        # ==========================================
        # FETCH STOREFRONT DATA (manage_storefront.py)
        # ==========================================
        if http_method == "GET" and raw_path == "/api/customer/storefront":
            table = dynamodb.Table(ARG_MENU_TABLE)
            return handle_get_storefront(table, tenant_id, tenant_slug, tenant)
        # ==========================================
        # CART MANAGEMENT (manage_cart.py)
        # ==========================================
        elif http_method == "POST" and raw_path == "/api/customer/cart":
            # TODO(orders): create a new cart item in the carts table with a
            # 128-bit random cartId (acting as a capability token) and 14-day TTL.
            raise ApiError(501, "This endpoint is not available yet", "not_implemented")

        elif http_method == "GET" and raw_path.startswith("/api/customer/cart/"):
            # TODO(orders): get a specific cart by tenantId and cartId, then
            # re-price items server-side against the menu table before returning.
            raise ApiError(501, "This endpoint is not available yet", "not_implemented")

        elif http_method == "PUT" and raw_path.startswith("/api/customer/cart/"):
            # TODO(orders): update cart attributes conditionally on version;
            # set remindDate if an email is added for the first time.
            raise ApiError(501, "This endpoint is not available yet", "not_implemented")
        elif http_method == "POST" and raw_path == "/api/customer/cart/unsubscribe":
            # TODO(orders): clear reminderStage and remove the cart item from the
            # byReminderStage GSI based on email/cart capability token.
            raise ApiError(501, "This endpoint is not available yet", "not_implemented")
        # ==========================================
        # CREATE ORDERS (manage_orders.py)
        # ==========================================
        elif http_method == "POST" and raw_path == "/api/customer/orders":
            # order state transition.
            # TODO(orders): use TransactWriteItems to insert the order into the
            # orders table (attribute_not_exists check) and delete the source
            # cart. Re-prices server-side.
            raise ApiError(501, "This endpoint is not available yet", "not_implemented")
        elif http_method == "GET" and raw_path.startswith("/api/customer/orders/"):
            # view order details, no state transition.
            # order payment link available, payment takes place thorugh stripe.
            # TODO(orders): retrieve order status, lines, and totals for
            # customer confirmation or edit/cancel links.
            raise ApiError(501, "This endpoint is not available yet", "not_implemented")

        raise ApiError(404, "Route not found", "route_not_found")
    except ApiError as e:
        # Expected 4xx: log without a traceback so it doesn't read as a defect.
        logger.warning(
            "customer request rejected request_id=%s slug=%s route=%s %s: %s",
            request_id,
            tenant_slug,
            http_method,
            raw_path,
            e.message,
        )
        return to_response(e, request_id)
    except Exception as e:
        # Boundary catch-all. Anything escaping here would be an uncaught
        # exception: APIGW would return a bodiless 502 and the client would
        # have nothing to report. logger.exception preserves the traceback.
        logger.exception(
            "customer request failed request_id=%s tenant_id=%s slug=%s route=%s %s",
            request_id,
            tenant_id,
            tenant_slug,
            http_method,
            raw_path,
        )
        return to_response(e, request_id)
