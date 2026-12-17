"""
Single API Gateway proxy-response builder for JSON bodies.

boto3's DynamoDB resource layer returns every "N" attribute as
decimal.Decimal, which `json.dumps` refuses to serialize. Routing all JSON
responses through here means one place owns the encoding rules.
"""

import json
from decimal import Decimal


def _json_default(value):
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, set):
        return sorted(value)
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def json_response(status, body):
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json"},
        "body": json.dumps(body, default=_json_default),
    }
