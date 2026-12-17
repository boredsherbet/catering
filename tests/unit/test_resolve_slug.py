"""Unit tests for shared.resolve_slug.resolve_slug.

External dependencies isolated here:
- DynamoDB tenants table + bySlug GSI -> moto fake (``tenants_table``
  fixture in conftest.py, which mirrors infra/env/dev/dynamodb.tf).
- The module-level ``dynamodb`` resource and ``SLUG_CACHE`` live in
  shared/resolve_slug.py, so the cache is cleared around every test and the
  DDB seam is patched only for the zero-call / error-injection cases.
- Wall clock -> ``time_machine.travel(..., tick=False)`` so expiration is
  deterministic and ``int(time.time())`` is exact (whole-second times only).

Expiry contract (see shared/resolve_slug.py):
``cached["expires_at"] > time.time()``. The entry is valid strictly *before*
``expires_at``; at exactly ``expires_at`` it is expired and the function
requeries DynamoDB.

Deliberately NOT covered:
- Duplicate slugs. ``Limit=1`` makes the result arbitrary; uniqueness must be
  enforced on the write path, not by resolve_slug.
"""

from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import MagicMock

import pytest
import time_machine
from botocore.exceptions import BotoCoreError, ClientError

import shared.resolve_slug as resolve_slug_module

NOW = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)
NOW_TS = int(NOW.timestamp())
SLUG = "acme"


@pytest.fixture(autouse=True)
def clear_slug_cache():
    """SLUG_CACHE is module-global; never let one test see another's entry."""
    resolve_slug_module.SLUG_CACHE.clear()
    yield
    resolve_slug_module.SLUG_CACHE.clear()


def seed_tenant(tenants_table, tenant_id, slug=SLUG, **attrs):
    item = {"tenantId": tenant_id, "slug": slug}
    item.update(attrs)
    tenants_table.put_item(Item=item)
    return item


def cache_entry(tenant_id, expires_at, **attrs):
    tenant = {"tenantId": tenant_id, "slug": SLUG}
    tenant.update(attrs)
    return {"tenant": tenant, "expires_at": expires_at}


def dynamo_client_error():
    return ClientError(
        {"Error": {"Code": "InternalServerError", "Message": "boom"}},
        "Query",
    )


def patch_failing_dynamodb(monkeypatch, error):
    fake_table = MagicMock()
    fake_table.query.side_effect = error
    mock_dynamo = MagicMock()
    mock_dynamo.Table.return_value = fake_table
    monkeypatch.setattr(resolve_slug_module, "dynamodb", mock_dynamo)
    return fake_table


# --- guard: falsy slug is an execution leaf ---------------------------------


@pytest.mark.parametrize("slug", [None, ""])
def test_falsy_slug_returns_none_without_touching_dynamodb(monkeypatch, slug):
    mock_dynamo = MagicMock()
    monkeypatch.setattr(resolve_slug_module, "dynamodb", mock_dynamo)

    assert resolve_slug_module.resolve_slug(slug) is None
    mock_dynamo.Table.assert_not_called()


# --- cache hit --------------------------------------------------------------


def test_fresh_cache_hit_returns_tenant_without_querying(monkeypatch):
    mock_dynamo = MagicMock()
    monkeypatch.setattr(resolve_slug_module, "dynamodb", mock_dynamo)
    entry = cache_entry("t-cached", NOW_TS + 1, business_name="Cached")
    resolve_slug_module.SLUG_CACHE[SLUG] = entry

    with time_machine.travel(NOW, tick=False):
        assert resolve_slug_module.resolve_slug(SLUG) == entry["tenant"]

    mock_dynamo.Table.assert_not_called()
    # A hit returns and leaves the entry in place; only expiry deletes it.
    assert resolve_slug_module.SLUG_CACHE[SLUG] == entry


# --- cold miss --------------------------------------------------------------


def test_cold_miss_queries_and_populates_cache(tenants_table):
    seed_tenant(
        tenants_table,
        "t-live",
        business_name="Acme",
        timezone="America/New_York",
        leadTimeHours=24,
        cancellationCutoffHours=2,
        minimumOrderAmount=1500,
        contactEmail="orders@example.com",
        site_logo_url="https://cdn.example.com/logo.png",
        site_color="#111111",
        site_secondary_color="#222222",
        pickup_hours="Mon-Fri 09:00-17:00",
        delivery_available=True,
        email="owner@example.com",
        stripeAccountId="acct_secret",
    )
    # Full bySlug projection: table/index keys plus every non-key attribute in
    # infra/env/dev/dynamodb.tf. email and stripeAccountId are deliberately
    # absent from the projection and must not appear.
    expected = {
        "tenantId": "t-live",
        "slug": SLUG,
        "business_name": "Acme",
        "timezone": "America/New_York",
        "leadTimeHours": Decimal(24),
        "cancellationCutoffHours": Decimal(2),
        "minimumOrderAmount": Decimal(1500),
        "contactEmail": "orders@example.com",
        "site_logo_url": "https://cdn.example.com/logo.png",
        "site_color": "#111111",
        "site_secondary_color": "#222222",
        "pickup_hours": "Mon-Fri 09:00-17:00",
        "delivery_available": True,
    }

    with time_machine.travel(NOW, tick=False):
        assert resolve_slug_module.resolve_slug(SLUG) == expected

    entry = resolve_slug_module.SLUG_CACHE[SLUG]
    assert entry["tenant"] == expected
    assert entry["expires_at"] == NOW_TS + resolve_slug_module.SLUG_CACHE_TTL_SECONDS


def test_queries_by_slug_not_tenant_id(tenants_table):
    seed_tenant(tenants_table, "t-first", slug="first", business_name="First")
    seed_tenant(tenants_table, "t-second", slug="second", business_name="Second")

    with time_machine.travel(NOW, tick=False):
        assert resolve_slug_module.resolve_slug("second") == {
            "tenantId": "t-second",
            "slug": "second",
            "business_name": "Second",
        }


def test_missing_slug_returns_none_without_negative_caching(tenants_table):
    assert resolve_slug_module.resolve_slug("ghost") is None
    assert "ghost" not in resolve_slug_module.SLUG_CACHE


def test_use_cache_false_bypasses_cache_requeries_and_replaces_entry(
    tenants_table, monkeypatch
):
    seed_tenant(tenants_table, "t-live", business_name="Live")
    expected = {"tenantId": "t-live", "slug": SLUG, "business_name": "Live"}
    old_entry = cache_entry("t-stale", NOW_TS + 100, business_name="Stale")
    resolve_slug_module.SLUG_CACHE[SLUG] = old_entry

    spy_table = MagicMock(wraps=tenants_table)
    spy_dynamo = MagicMock()
    spy_dynamo.Table.return_value = spy_table
    monkeypatch.setattr(resolve_slug_module, "dynamodb", spy_dynamo)

    with time_machine.travel(NOW, tick=False):
        assert resolve_slug_module.resolve_slug(SLUG, use_cache=False) == expected

    spy_dynamo.Table.assert_called_once_with(resolve_slug_module.TENANT_TABLE_NAME)
    spy_table.query.assert_called_once()
    # The old cached entry is gone and replaced by the newly queried tenant.
    new_entry = resolve_slug_module.SLUG_CACHE[SLUG]
    assert new_entry is not old_entry
    assert new_entry["tenant"] == expected
    assert (
        new_entry["expires_at"] == NOW_TS + resolve_slug_module.SLUG_CACHE_TTL_SECONDS
    )


# --- expiry boundary (expires_at > now means valid) -------------------------


def test_entry_at_exact_expiry_requeries(tenants_table):
    seed_tenant(tenants_table, "t-new", business_name="New")
    expected = {"tenantId": "t-new", "slug": SLUG, "business_name": "New"}
    resolve_slug_module.SLUG_CACHE[SLUG] = cache_entry("t-stale", NOW_TS)

    with time_machine.travel(NOW, tick=False):
        assert resolve_slug_module.resolve_slug(SLUG) == expected

    assert resolve_slug_module.SLUG_CACHE[SLUG]["tenant"] == expected


def test_expired_entry_with_no_row_returns_none_and_removes_stale(tenants_table):
    resolve_slug_module.SLUG_CACHE[SLUG] = cache_entry("t-stale", NOW_TS)

    with time_machine.travel(NOW, tick=False):
        assert resolve_slug_module.resolve_slug(SLUG) is None

    assert SLUG not in resolve_slug_module.SLUG_CACHE


def test_entry_past_expiry_requeries(tenants_table):
    seed_tenant(tenants_table, "t-new", business_name="New")
    expected = {"tenantId": "t-new", "slug": SLUG, "business_name": "New"}
    resolve_slug_module.SLUG_CACHE[SLUG] = cache_entry("t-stale", NOW_TS - 1)

    with time_machine.travel(NOW, tick=False):
        assert resolve_slug_module.resolve_slug(SLUG) == expected

    assert resolve_slug_module.SLUG_CACHE[SLUG]["tenant"] == expected


# --- DynamoDB failure -------------------------------------------------------


def test_query_client_error_propagates_without_caching(monkeypatch):
    fake_table = patch_failing_dynamodb(monkeypatch, dynamo_client_error())

    with pytest.raises(ClientError):
        resolve_slug_module.resolve_slug(SLUG)

    fake_table.query.assert_called_once()
    assert SLUG not in resolve_slug_module.SLUG_CACHE


def test_query_botocore_error_propagates_without_caching(monkeypatch):
    fake_table = patch_failing_dynamodb(monkeypatch, BotoCoreError())

    with pytest.raises(BotoCoreError):
        resolve_slug_module.resolve_slug(SLUG)

    fake_table.query.assert_called_once()
    assert SLUG not in resolve_slug_module.SLUG_CACHE


def test_expired_entry_with_client_error_propagates_and_clears_stale(monkeypatch):
    fake_table = patch_failing_dynamodb(monkeypatch, dynamo_client_error())
    resolve_slug_module.SLUG_CACHE[SLUG] = cache_entry("t-stale", NOW_TS - 1)

    with time_machine.travel(NOW, tick=False), pytest.raises(ClientError):
        resolve_slug_module.resolve_slug(SLUG)

    assert SLUG not in resolve_slug_module.SLUG_CACHE
    fake_table.query.assert_called_once()
