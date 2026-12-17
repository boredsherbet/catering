"""Unit tests for owner.manage_settings.handle_get_settings.

External dependencies isolated here:
- DynamoDB tenants table -> moto fake via the ``tenants_table`` fixture in
  conftest.py (mirrors infra/env/dev/dynamodb.tf).

The owner GetItem policy (infra/env/dev/lambda_policies.tf) is scoped by
LeadingKeys only; it does not restrict attributes, so the handler returns the
whole tenant row, including non-editable fields such as email. The
12-attribute allowlist in that policy applies to UpdateItem, not GetItem.

Deliberately NOT covered:
- ClientError/BotoCoreError propagation and to_response classification:
  handle_get_settings has no try/except, so bubbling is Python's default and
  the 403/429/500 translation belongs to the owner handler boundary.
"""

import json
from unittest.mock import MagicMock

import pytest

from owner.manage_settings import handle_get_settings
from shared.errors import ApiError


def seed_tenant(tenants_table, tenant_id, **attrs):
    item = {"tenantId": tenant_id}
    item.update(attrs)
    tenants_table.put_item(Item=item)
    return item


def test_returns_full_settings_for_claimed_tenant(tenants_table):
    seed_tenant(
        tenants_table,
        "t-a",
        email="owner@example.com",
        business_name="Acme Catering",
        timezone="America/New_York",
        leadTimeHours=24,
        cancellationCutoffHours=2,
        slug="acme",
        minimumOrderAmount=1500,
        contactEmail="orders@example.com",
        site_logo_url="https://cdn.example.com/logo.png",
        site_color="#111111",
        site_secondary_color="#222222",
        pickup_hours="Mon-Fri 09:00-17:00",
        delivery_available=True,
    )
    seed_tenant(tenants_table, "t-b", slug="other")
    expected = {
        "tenantId": "t-a",
        "email": "owner@example.com",
        "business_name": "Acme Catering",
        "timezone": "America/New_York",
        "leadTimeHours": 24,
        "cancellationCutoffHours": 2,
        "slug": "acme",
        "minimumOrderAmount": 1500,
        "contactEmail": "orders@example.com",
        "site_logo_url": "https://cdn.example.com/logo.png",
        "site_color": "#111111",
        "site_secondary_color": "#222222",
        "pickup_hours": "Mon-Fri 09:00-17:00",
        "delivery_available": True,
    }
    spy_table = MagicMock(wraps=tenants_table)

    response = handle_get_settings(spy_table, "t-a")

    assert response["statusCode"] == 200
    assert response["headers"] == {"content-type": "application/json"}
    assert json.loads(response["body"]) == expected
    spy_table.get_item.assert_called_once_with(Key={"tenantId": "t-a"})


def test_missing_tenant_returns_404_tenant_not_found(tenants_table):
    with pytest.raises(ApiError) as exc_info:
        handle_get_settings(tenants_table, "t-missing")

    assert exc_info.value.status == 404
    assert exc_info.value.code == "tenant_not_found"
    assert exc_info.value.message == "Tenant settings not found"
