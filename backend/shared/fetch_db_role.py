import os

import boto3
import botocore.session
from botocore.credentials import RefreshableCredentials

# edit environment in infra/env/dev/lambda_declare.tf
TENANT_ROLE_ARN = os.environ.get("TENANT_ROLE_ARN")

# stores dynamodb resources keyed by (role ARN, tenant leading key). Each cached
# resource refreshes its own assumed-role credentials, so a warm container keeps
# working past the ~1h STS credential lifetime.
_SESSION_CACHE = {}


def get_tenant_dynamodb(leading_key: str, session_tag_key: str):
    """
    Returns a DDB resource using the assumable role provided in env.
    Specify leading_key (e.g. tenant_id) and the session tag key whose value is
    set to leading_key. The tag key must be the one the role's IAM policy
    references as aws:PrincipalTag/<key>; it is not a DynamoDB primary key.

    The returned resource is cached per (role ARN, leading_key) and refreshes
    its credentials automatically before they expire.
    """
    if not TENANT_ROLE_ARN:
        raise ValueError(
            "TENANT_ROLE_ARN must be specified to retrieve a specific scoped API role."
        )

    # Modules that don't assume a role are declared with a blank session_tag_key
    # in Terraform; reaching this helper without one is a misconfiguration,
    # not a per-request error.
    if not session_tag_key:
        raise ValueError(
            "session tag key must be specified to retrieve a specific scoped API role."
        )

    # Cache key includes the role ARN so future roles used in one process can't
    # collide on the same leading_key. The cached resource refreshes its own
    # credentials, so no per-request re-assume is needed.
    cache_key = (TENANT_ROLE_ARN, leading_key, session_tag_key)
    if cache_key in _SESSION_CACHE:
        return _SESSION_CACHE[cache_key]

    # Created once per cache miss and closed over by the refresh callback.
    sts_client = boto3.client("sts")

    # No try/except: an STS ClientError (bad role ARN, untrusted tag, denied
    # assume) propagates to the caller's boundary, which logs it once with the
    # request context and classifies it via to_response(). A failed background
    # refresh likewise surfaces on the next DynamoDB call.
    def _refresh():
        response = sts_client.assume_role(
            RoleArn=TENANT_ROLE_ARN,
            RoleSessionName=leading_key,
            Tags=[{"Key": session_tag_key, "Value": leading_key}],
        )
        creds = response["Credentials"]
        return {
            "access_key": creds["AccessKeyId"],
            "secret_key": creds["SecretAccessKey"],
            "token": creds["SessionToken"],
            "expiry_time": creds["Expiration"].isoformat(),
        }

    refreshable = RefreshableCredentials.create_from_metadata(
        metadata=_refresh(),
        refresh_using=_refresh,
        method="sts-assume-role",
    )

    botocore_session = botocore.session.get_session()
    botocore_session._credentials = refreshable
    session = boto3.Session(botocore_session=botocore_session)
    # get ddb
    ddb = session.resource("dynamodb")

    # Cache it and return it
    _SESSION_CACHE[cache_key] = ddb
    return ddb
