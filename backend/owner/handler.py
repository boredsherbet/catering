import json
import logging
import os

from owner.manage_menu import handle_get_menu, handle_publish_menu
from owner.manage_settings import handle_get_settings, handle_publish_settings
from shared.errors import ApiError, to_response
from shared.fetch_db_role import get_tenant_dynamodb

logger = logging.getLogger(__name__)

# get env vars.
ARG_SESSION_TAG_KEY = os.environ["SESSION_TAG_KEY"]
ARG_MENU_TABLE = os.environ["MENU_TABLE_NAME"]
ARG_ORDERS_TABLE = os.environ["ORDER_TABLE_NAME"]
ARG_TENANTS_TABLE = os.environ["TENANT_TABLE_NAME"]
ARG_TENANT_ROLE_ARN = os.environ["TENANT_ROLE_ARN"]


# NOTE: no warm cache of assets here, needs to assume aux. role


def lambda_handler(event, context):
    request_id = event.get("requestContext", {}).get("requestId")
    http_method = event.get("requestContext", {}).get("http", {}).get("method")
    raw_path = event.get("rawPath")
    path_parameters = event.get("pathParameters") or {}
    query_parameters = event.get("queryStringParameters") or {}  # noqa: F841
    tenant_id = None

    # ==========================================
    # ROUTER LOGIC
    # ==========================================
    try:
        # Extract tenant ID from verified JWT claims, no slug fetch here.
        tenant_id = (
            event.get("requestContext", {})
            .get("authorizer", {})
            .get("jwt", {})
            .get("claims", {})
            .get("custom:tenant_id")
        )

        if not tenant_id:
            raise ApiError(
                401, "Unauthorized: Missing tenant ID", "missing_tenant_claim"
            )

        # Get isolated DDB resource via STS AssumeRole & session tags
        dynamodb = get_tenant_dynamodb(
            tenant_id, ARG_SESSION_TAG_KEY, role_arn=ARG_TENANT_ROLE_ARN
        )

        # ==========================================
        # MENU MANAGEMENT (manage_menu.py)
        # ==========================================
        if http_method == "GET" and raw_path == "/api/owner/menu":
            table = dynamodb.Table(ARG_MENU_TABLE)
            return handle_get_menu(table, tenant_id)

        elif http_method == "POST" and raw_path == "/api/owner/menu":
            table = dynamodb.Table(ARG_MENU_TABLE)
            body = json.loads(event.get("body") or "{}")
            return handle_publish_menu(table, tenant_id, body)

        # ==========================================
        # SETTINGS MANAGEMENT (manage_settings.py)
        # ==========================================
        elif http_method == "GET" and raw_path == "/api/owner/settings":
            table = dynamodb.Table(ARG_TENANTS_TABLE)
            return handle_get_settings(table, tenant_id)

        elif http_method == "PATCH" and raw_path == "/api/owner/settings":
            table = dynamodb.Table(ARG_TENANTS_TABLE)
            body = json.loads(event.get("body") or "{}")
            return handle_publish_settings(table, tenant_id, body, event)

        # ==========================================
        # ORDERS MANAGEMENT (manage_orders.py)
        # ==========================================
        elif http_method == "GET" and raw_path == "/api/owner/orders":
            # TODO(orders): list restaurant orders filtered by status using the
            # order indexes.
            raise ApiError(501, "This endpoint is not available yet", "not_implemented")

        elif (
            http_method == "GET"
            and raw_path.startswith("/api/owner/orders/")
            and "orderId" in path_parameters
        ):
            # TODO(orders): fetch detailed information for a specific order ID.
            raise ApiError(501, "This endpoint is not available yet", "not_implemented")

        elif (
            http_method == "PATCH"
            and raw_path.startswith("/api/owner/orders/")
            and "orderId" in path_parameters
        ):
            # TODO(orders): update order statuses such as accepting, refusing,
            # marking ready, or fulfilling orders.
            raise ApiError(501, "This endpoint is not available yet", "not_implemented")

        raise ApiError(404, "Route not found", "route_not_found")

    except ApiError as e:
        # Expected 4xx: the raising code already chose the status. Log without a
        # traceback -- a rejected request is a normal outcome, not a defect, and
        # logger.exception here would bury real bugs in noise.
        logger.warning(
            "owner request rejected request_id=%s route=%s %s: %s",
            request_id,
            http_method,
            raw_path,
            e.message,
        )
        return to_response(e, request_id)
    except json.JSONDecodeError as e:
        # Keep the malformed payload for debugging, but truncated: an oversized
        # or hostile body should not bloat the log group.
        logger.warning(
            "malformed body request_id=%s route=%s %s: %.500s",
            request_id,
            http_method,
            raw_path,
            event.get("body"),
        )
        return to_response(e, request_id)
    except Exception as e:
        # Boundary catch-all. Anything escaping here would be an uncaught
        # exception: APIGW would return a bodiless 502 and the client would
        # have nothing to report. logger.exception preserves the traceback.
        logger.exception(
            "owner request failed request_id=%s tenant_id=%s route=%s %s",
            request_id,
            tenant_id,
            http_method,
            raw_path,
        )
        return to_response(e, request_id)
