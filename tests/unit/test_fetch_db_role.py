"""Unit tests for shared.fetch_db_role.get_tenant_dynamodb.

What is covered: the two misconfiguration guards, the per-(role, tenant, tag)
cache, the exact AssumeRole request that carries tenant scope, and the
credentials-refresh behaviour of the cached resource.

Seams, and why:
- STS is a ``unittest.mock.Mock``. moto would answer AssumeRole, but it keeps
  no call ledger, so "a cache hit did not re-assume" would be unobservable,
  and it happily assumes roles that do not exist, so it cannot produce the
  ClientError paths. A Mock records calls and can be told to raise.
- DynamoDB is real-moto (``mock_aws``) only in the two tests that need a
  signed request, because signing is what makes botocore consult the
  credentials. The other tests never send a request.
- ``time_machine`` moves the clock botocore compares the fixed
  ``_expiry_time`` against; the 1h lifetime is left at the STS default, so
  the SDK's own 15min advisory / 10min mandatory windows do the deciding.

Deliberately NOT covered here (per project decisions):
- Cross-tenant denial. This function only hands out a scoped handle; it
  reads no tenant data. moto does not evaluate IAM policies or session
  tags, so the proof that tenant A's credentials cannot read tenant B's
  partition belongs in the integration suite against real IAM.
- The ClientError -> HTTP mapping. That is shared.errors.to_response's job.
  These tests only prove the ClientError reaches the caller.
"""

import itertools
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import pytest
import time_machine
from botocore.exceptions import ClientError
from moto import mock_aws

from shared import fetch_db_role
from shared.fetch_db_role import get_tenant_dynamodb

# Static clock anchors. No test reads the wall clock: time_machine freezes now
# at ISSUED_AT, and every other instant in this file derives from the first two.
ISSUED_AT = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
CREDENTIAL_LIFETIME = timedelta(hours=1)
EXPIRY = ISSUED_AT + CREDENTIAL_LIFETIME


def _credentials_response(expires_at):
    """Shape-compatible STS AssumeRole response with an explicit expiry."""
    return {
        "Credentials": {
            "AccessKeyId": "ASIAFAKE",
            "SecretAccessKey": "secret",
            "SessionToken": "token",
            "Expiration": expires_at,
        }
    }


@pytest.fixture(autouse=True)
def clear_session_cache():
    """Reset the module-level cache around every test.

    Before: a leftover entry would let a test pass on another test's resource
    and never exercise its own code path. After: a resource built inside
    mock_aws() must not outlive that mock, or a later use would be a real
    network call against a stubber that is no longer switched on.
    """
    fetch_db_role._SESSION_CACHE.clear()
    yield
    fetch_db_role._SESSION_CACHE.clear()


@pytest.fixture
def sts(monkeypatch):
    """Replace the STS client the module builds on a cache miss.

    Expiries are static, derived from ISSUED_AT: call n expires n hours after
    it, so a refresh always returns credentials that outlive the frozen now
    without the fake ever consulting the clock itself.
    """
    client = Mock()
    issued = itertools.count(1)
    client.assume_role.side_effect = lambda **_: _credentials_response(
        ISSUED_AT + next(issued) * CREDENTIAL_LIFETIME
    )
    monkeypatch.setattr(fetch_db_role.boto3, "client", lambda *a, **kw: client)
    return client


def test_missing_role_arn_raises_value_error_before_calling_aws(
    monkeypatch, sts
):
    monkeypatch.setattr(fetch_db_role, "TENANT_ROLE_ARN", None)

    with pytest.raises(ValueError, match="TENANT_ROLE_ARN"):
        get_tenant_dynamodb("tenant-a", "tenant_id")

    sts.assume_role.assert_not_called()
    assert fetch_db_role._SESSION_CACHE == {}


def test_missing_session_tag_key_raises_value_error_before_calling_aws(sts):
    with pytest.raises(ValueError, match="session tag key"):
        get_tenant_dynamodb("tenant-a", "")

    sts.assume_role.assert_not_called()
    assert fetch_db_role._SESSION_CACHE == {}


def test_cache_miss_assumes_once_with_tenant_scope_and_caches_resource(sts):
    ddb = get_tenant_dynamodb("tenant-a", "tenant_id")

    sts.assume_role.assert_called_once_with(
        RoleArn=fetch_db_role.TENANT_ROLE_ARN,
        RoleSessionName="tenant-a",
        Tags=[{"Key": "tenant_id", "Value": "tenant-a"}],
    )
    assert ddb.meta.service_name == "dynamodb"
    assert list(fetch_db_role._SESSION_CACHE) == [
        (fetch_db_role.TENANT_ROLE_ARN, "tenant-a", "tenant_id")
    ]
    assert next(iter(fetch_db_role._SESSION_CACHE.values())) is ddb


def test_cached_resource_is_reused_without_reassume(sts):
    first = get_tenant_dynamodb("tenant-a", "tenant_id")
    second = get_tenant_dynamodb("tenant-a", "tenant_id")

    assert second is first
    assert sts.assume_role.call_count == 1


def test_credentials_are_not_refreshed_well_before_expiry(sts):
    with mock_aws(), time_machine.travel(ISSUED_AT, tick=False) as traveller:
        ddb = get_tenant_dynamodb("tenant-a", "tenant_id")
        # 55 minutes of life left: outside botocore's 15min window.
        traveller.move_to(EXPIRY - timedelta(minutes=55))
        ddb.meta.client.list_tables()

    assert sts.assume_role.call_count == 1


def test_credentials_are_refreshed_inside_the_mandatory_window(sts):
    with mock_aws(), time_machine.travel(ISSUED_AT, tick=False) as traveller:
        ddb = get_tenant_dynamodb("tenant-a", "tenant_id")
        # 5 minutes remain: inside the 10min mandatory refresh window, so
        # the next signed request re-assumes before it goes out.
        traveller.move_to(EXPIRY - timedelta(minutes=5))
        ddb.meta.client.list_tables()

    assert sts.assume_role.call_count == 2
    first, second = sts.assume_role.call_args_list
    # The refresh callback closes over the scope values: if a refactor ever
    # drops the session tag here, the second session would be unscoped.
    assert second.kwargs == first.kwargs
    # Refreshed in place: same cached resource, new credentials.
    assert ddb is fetch_db_role._SESSION_CACHE[
        (fetch_db_role.TENANT_ROLE_ARN, "tenant-a", "tenant_id")
    ]


def test_initial_assume_client_error_propagates_without_caching(sts):
    sts.assume_role.side_effect = ClientError(
        {"Error": {"Code": "AccessDenied", "Message": "not authorized"}},
        "AssumeRole",
    )

    with pytest.raises(ClientError):
        get_tenant_dynamodb("tenant-a", "tenant_id")

    assert sts.assume_role.call_count == 1
    assert fetch_db_role._SESSION_CACHE == {}


def test_refresh_client_error_propagates_to_the_caller(sts):
    calls = {"count": 0}

    def fail_after_first(**kwargs):
        calls["count"] += 1
        if calls["count"] > 1:
            raise ClientError(
                {"Error": {"Code": "Throttling", "Message": "Rate exceeded"}},
                "AssumeRole",
            )
        return _credentials_response(EXPIRY)

    sts.assume_role.side_effect = fail_after_first

    with mock_aws(), time_machine.travel(ISSUED_AT, tick=False) as traveller:
        ddb = get_tenant_dynamodb("tenant-a", "tenant_id")
        traveller.move_to(EXPIRY - timedelta(minutes=5))
        with pytest.raises(ClientError):
            ddb.meta.client.list_tables()

    assert sts.assume_role.call_count == 2


def test_each_tenant_gets_its_own_session_and_cache_entry(sts):
    first = get_tenant_dynamodb("tenant-a", "tenant_id")
    second = get_tenant_dynamodb("tenant-b", "tenant_id")

    assert second is not first
    assert sts.assume_role.call_count == 2
    assert [c.kwargs["RoleSessionName"] for c in sts.assume_role.call_args_list] == [
        "tenant-a",
        "tenant-b",
    ]
    assert [c.kwargs["Tags"] for c in sts.assume_role.call_args_list] == [
        [{"Key": "tenant_id", "Value": "tenant-a"}],
        [{"Key": "tenant_id", "Value": "tenant-b"}],
    ]
    assert len(fetch_db_role._SESSION_CACHE) == 2
