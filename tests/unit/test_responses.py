"""Unit tests for shared.responses.json_response (pure function, no AWS).

Contract of the API Gateway proxy response:
- statusCode passes the HTTP status through unchanged.
- headers are exactly application/json.
- body is a JSON string (clients parse it; they do not receive a dict).
- DynamoDB's boto3 resource types serialize predictably:
  - Decimal integral values ("24", "1500.00") become JSON integers.
  - Decimal fractional values ("12.50") become JSON floats.
  - sets become sorted JSON arrays so output is deterministic.
- Any other non-serializable value raises TypeError rather than silently
  producing malformed output.

Deliberately NOT covered:
- handler-level response shapes (those are asserted in handler tests).
"""

import json
from decimal import Decimal

import pytest

from shared.responses import json_response


def test_envelope_matches_api_gateway_proxy_contract():
    body = {"menu": [], "modifiers": {}}
    response = json_response(201, body)

    assert response["statusCode"] == 201
    assert response["headers"] == {"content-type": "application/json"}
    # API Gateway sends body through as-is, so it must already be a string.
    assert isinstance(response["body"], str)
    assert json.loads(response["body"]) == body


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (Decimal(24), 24),
        (Decimal("1500.00"), 1500),
        (Decimal(0), 0),
        (Decimal("-3.00"), -3),
        (Decimal("12.50"), 12.5),
        (Decimal("-0.25"), -0.25),
    ],
)
def test_decimal_encodes_as_int_when_integral_else_float(value, expected):
    response = json_response(200, {"amount": value})
    decoded = json.loads(response["body"])["amount"]

    assert decoded == expected
    assert type(decoded) is type(expected)


def test_set_encodes_as_sorted_array():
    response = json_response(200, {"tags": {"b", "a", "c"}})
    assert json.loads(response["body"]) == {"tags": ["a", "b", "c"]}


def test_empty_set_encodes_as_empty_array():
    response = json_response(200, {"tags": set()})
    assert json.loads(response["body"]) == {"tags": []}


def test_nested_set_and_decimal_together():
    # sorted() orders the Decimals, then the encoder applies the default hook
    # to each Decimal in the returned list.
    body = {"row": {"prices": {Decimal(2), Decimal(1)}}}
    response = json_response(200, body)
    assert json.loads(response["body"]) == {"row": {"prices": [1, 2]}}


class _Unserializable:
    pass


def test_unserializable_value_raises_type_error_with_type_name():
    with pytest.raises(
        TypeError, match="Object of type _Unserializable is not JSON serializable"
    ):
        json_response(200, {"bad": _Unserializable()})
