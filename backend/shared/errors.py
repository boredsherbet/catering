"""
Central error type and the single botocore -> API Gateway translation point.

Pattern: data-access code raises, the lambda boundary translates. This is the
Python analogue of `fn handler() -> Result<Response, AppError>` plus
`impl IntoResponse for AppError`: call sites `?`-out, and one place decides
what the client is allowed to see.

NOTE: `ClientError` descends from `Exception` directly, NOT from
`BotoCoreError`, so both branches below are required. `ClientError` means "the
service returned an error response" and carries an `Error.Code`;
`BotoCoreError` covers failures that happen before any response exists
(connect/read timeouts, endpoint resolution, param validation, credentials).
"""

import json
import logging

from botocore.exceptions import BotoCoreError, ClientError

from shared.responses import json_response

logger = logging.getLogger(__name__)

# Service error codes worth honouring explicitly. Anything absent falls back to
# an opaque 500: a botocore message is never echoed to the client, because
# those embed table names, ARNs and request ids.
_CLIENT_ERROR_MAP = {
    # Row-level isolation rides on dynamodb:LeadingKeys + the assumed role's
    # session tag, so a scoping bug or missing tag lands here. Distinct from
    # 500 on purpose: one is "you may not", the other is "we broke".
    "AccessDeniedException": (403, "Forbidden"),
    # Call sites that know the semantics should catch this themselves and
    # raise ApiError with the right status (e.g. 404 when the row should
    # exist, 409 when the client should re-read and retry).
    "ConditionalCheckFailedException": (409, "Request conflicts with current state"),
    "ValidationException": (400, "Invalid request"),
    # botocore already retries these; reaching here means the budget is spent.
    "ProvisionedThroughputExceededException": (429, "Too many requests"),
    "ThrottlingException": (429, "Too many requests"),
    "RequestLimitExceeded": (429, "Too many requests"),
}


class ApiError(Exception):
    """A failure whose HTTP status the raising code has already decided."""

    def __init__(self, status, message, code=None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.code = code


def _response(status, message, code=None, request_id=None):
    body = {"error": message}
    if code:
        body["code"] = code
    # Echoed so a user report ("I got request_id X") is greppable in CloudWatch
    # without X-Ray: filter @message like "X" in Logs Insights.
    if request_id:
        body["request_id"] = request_id
    return json_response(status, body)


def to_response(exc, request_id=None):
    """
    Translate any exception into an API Gateway proxy response. Never raises.

    This function only *classifies*; it does not log the traceback. The caller
    owns that, because only the caller has the correlation context (request id,
    tenant, route). Classification decisions that the caller cannot infer --
    a tenancy denial, an AWS code with no mapping -- are logged here.

    `request_id` is the API Gateway id from `event.requestContext.requestId`.
    """
    if isinstance(exc, ApiError):
        # Known API Error, e.g. user validation.
        return _response(exc.status, exc.message, exc.code, request_id)

    if isinstance(exc, ClientError):
        # Botocore Error.
        error = exc.response.get("Error", {})
        aws_code = error.get("Code", "")
        mapped = _CLIENT_ERROR_MAP.get(aws_code)
        if mapped is not None:
            status, message = mapped
            if status == 403:
                # A denial is a scoping/config defect on our side, not a
                # client mistake: keep the body opaque, make it chaseable.
                logger.warning(
                    "classified %s as %d: %s", aws_code, status, error.get("Message")
                )
            return _response(status, message, aws_code, request_id)
        # Mapping gap: the code is not in the table above. Flag it so it gets
        # added rather than silently becoming a 500 forever.
        logger.warning("unmapped AWS error code %r -> 500", aws_code)
        return _response(500, "Internal Server Error", request_id=request_id)

    if isinstance(exc, BotoCoreError):
        # Transport or config failure: no response ever existed.
        return _response(500, "Internal Server Error", request_id=request_id)

    if isinstance(exc, json.JSONDecodeError):
        return _response(
            400, "Invalid request body: malformed JSON", "malformed_json", request_id
        )

    return _response(500, "Internal Server Error", request_id=request_id)
