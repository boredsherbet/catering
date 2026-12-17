"""Shared pytest scaffolding for unit tests.

Runs before any test module is imported, which matters: the backend reads
env vars and builds boto3 clients at import time (e.g.
``backend/shared/convert_menu.py`` does ``os.environ["MENU_RANGE_KEY"]``).
So this file pins test env vars and puts ``backend/`` on ``sys.path``
first -- mirroring how Lambda packages ``source_dir = "backend"``, which
is why handlers import as ``shared.convert_menu``, ``owner.handler``, etc.

moto is imported at module scope (not lazily) on purpose: importing
``moto.core.models`` appends its botocore stubber to botocore's
``BUILTIN_HANDLERS``, and boto3 clients copy those handlers when they are
created. Backend modules build clients at import time
(``backend/customer/handler.py`` does ``boto3.resource("dynamodb")``), so
moto must be imported before any backend module or those clients bypass the
mock and hit real AWS.
"""

import os
import sys
from pathlib import Path

# Imported for its side effect, before anything under backend/ is imported:
# importing moto.core.models registers the botocore stubber in
# BUILTIN_HANDLERS, and clients created before that never receive it.
# Backend modules create boto3 clients at import time, so this ordering is
# what lets the per-test mock_aws() fixture intercept them. Do not make this
# lazy or move it below the backend import path setup.
import moto  # noqa: F401
import pytest

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Pinned (not setdefault): a developer shell leaking real table names or
# credentials into the test process must not change what tests talk to.
TEST_ENV = {
    "AWS_DEFAULT_REGION": "us-east-2",
    "AWS_ACCESS_KEY_ID": "testing",
    "AWS_SECRET_ACCESS_KEY": "testing",
    "AWS_SESSION_TOKEN": "testing",
    "AWS_EC2_METADATA_DISABLED": "true",
    "TENANT_TABLE_NAME": "test-tenants",
    "MENU_TABLE_NAME": "test-menu",
    "ORDER_TABLE_NAME": "test-orders",
    "CART_TABLE_NAME": "test-carts",
    # Values Terraform actually injects (infra/env/dev/dynamodb.tf,
    # lambda_declare.tf): menu PK tenantId, SK typeAndKey, tag key tenant_id.
    "MENU_HASH_KEY": "tenantId",
    "MENU_RANGE_KEY": "typeAndKey",
    "SESSION_TAG_KEY": "tenant_id",
    "TENANT_ROLE_ARN": "arn:aws:iam::123456789012:role/test-tenant-role",
}
os.environ.update(TEST_ENV)

os.environ["AWS_ACCESS_KEY_ID"] = "testing"
os.environ["AWS_SECRET_ACCESS_KEY"] = "testing"
os.environ["AWS_SECURITY_TOKEN"] = "testing"
os.environ["AWS_SESSION_TOKEN"] = "testing"
os.environ["AWS_DEFAULT_REGION"] = "us-east-2"


def _create_tenants_table(dynamodb):
    """Mirror aws_dynamodb_table.tenants + bySlug GSI (dynamodb.tf)."""
    return dynamodb.create_table(
        TableName=TEST_ENV["TENANT_TABLE_NAME"],
        KeySchema=[{"AttributeName": "tenantId", "KeyType": "HASH"}],
        AttributeDefinitions=[
            {"AttributeName": "tenantId", "AttributeType": "S"},
            {"AttributeName": "slug", "AttributeType": "S"},
        ],
        BillingMode="PAY_PER_REQUEST",
        GlobalSecondaryIndexes=[
            {
                "IndexName": "bySlug",
                "KeySchema": [{"AttributeName": "slug", "KeyType": "HASH"}],
                "Projection": {
                    "ProjectionType": "INCLUDE",
                    "NonKeyAttributes": [
                        "business_name",
                        "timezone",
                        "leadTimeHours",
                        "cancellationCutoffHours",
                        "slug",
                        "minimumOrderAmount",
                        "contactEmail",
                        "site_logo_url",
                        "site_color",
                        "site_secondary_color",
                        "pickup_hours",
                        "delivery_available",
                    ],
                },
            }
        ],
    )


def _create_menu_table(dynamodb):
    """Mirror aws_dynamodb_table.menu (dynamodb.tf)."""
    dynamodb.create_table(
        TableName=TEST_ENV["MENU_TABLE_NAME"],
        KeySchema=[
            {"AttributeName": "tenantId", "KeyType": "HASH"},
            {"AttributeName": "typeAndKey", "KeyType": "RANGE"},
        ],
        AttributeDefinitions=[
            {"AttributeName": "tenantId", "AttributeType": "S"},
            {"AttributeName": "typeAndKey", "AttributeType": "S"},
        ],
        BillingMode="PAY_PER_REQUEST",
    )
    # TTL is a table-level setting on the client, not the resource.
    dynamodb.meta.client.update_time_to_live(
        TableName=TEST_ENV["MENU_TABLE_NAME"],
        TimeToLiveSpecification={"Enabled": True, "AttributeName": "expiresAt"},
    )
    return dynamodb.Table(TEST_ENV["MENU_TABLE_NAME"])


@pytest.fixture
def mock_dynamodb():
    """One moto environment with both in-use tables created (decision D2:
    tenants + menu only; carts/orders deferred to Phase 4 -- handlers only
    need their names for now). Requesting tenants_table and menu_table in
    the same test shares this single mock via fixture caching."""
    import boto3
    from moto import mock_aws

    with mock_aws():
        dynamodb = boto3.resource("dynamodb", region_name="us-east-2")
        _create_tenants_table(dynamodb)
        _create_menu_table(dynamodb)
        yield dynamodb


@pytest.fixture
def tenants_table(mock_dynamodb):
    """Empty moto tenants table (resource API)."""
    return mock_dynamodb.Table(TEST_ENV["TENANT_TABLE_NAME"])


@pytest.fixture
def menu_table(mock_dynamodb):
    """Empty moto menu table (resource API), TTL on expiresAt enabled."""
    return mock_dynamodb.Table(TEST_ENV["MENU_TABLE_NAME"])
