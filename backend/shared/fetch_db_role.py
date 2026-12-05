import os
import boto3
from botocore.exceptions import ClientError

# edit environment in infra/env/dev/lambda_declare.tf
ASSUMABLE_ROLE_ARN = os.environ.get("TENANT_ROLE_ARN")

# stores dynamodb session linked resources keyed by the tenant_id.
_SESSION_CACHE = {}


def get_tenant_dynamodb(leading_key: str, pk_name: str):
    """
    Returns a DDB client using the assumable role provided in env.
    Specify leading_key (e.g. tenant_id) and primary key attribute name.
    """
    if not ASSUMABLE_ROLE_ARN:
        raise ValueError(
            "ASSUMABLE_ROLE_ARN must be specified to retrieve a specific scoped API role."
        )

    # check the cache first. cache is funciton-scoped so no IAM issues
    if leading_key in _SESSION_CACHE:
        return _SESSION_CACHE[leading_key]

    sts_client = boto3.client("sts")

    try:
        # get role
        response = sts_client.assume_role(
            RoleArn=ASSUMABLE_ROLE_ARN,
            RoleSessionName=leading_key,
            Tags=[{"Key": pk_name, "Value": leading_key}],
        )
        creds = response["Credentials"]
        # start session
        session = boto3.Session(
            aws_access_key_id=creds["AccessKeyId"],
            aws_secret_access_key=creds["SecretAccessKey"],
            aws_session_token=creds["SessionToken"],
        )
        # get ddb
        ddb = session.resource("dynamodb")

        # Cache it and return it
        _SESSION_CACHE[leading_key] = ddb
        return ddb

    except ClientError as e:
        # Log or handle STS failure (e.g., role ARN incorrect, tags invalid)
        print(f"Failed to assume tenant role for {leading_key}: {e}")
        raise
