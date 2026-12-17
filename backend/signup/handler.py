import os
import uuid

import boto3

ARG_TENANTS_TABLE = os.environ["TENANT_TABLE_NAME"]
dynamodb = boto3.resource("dynamodb")
tenants_table = dynamodb.Table(ARG_TENANTS_TABLE)
cognito = boto3.client("cognito-idp")


def lambda_handler(event, context):
    # extract user info from event
    user_attributes = event.get("request", {}).get("userAttributes", {})
    existing_tenant_id = user_attributes.get("custom:tenant_id")
    if existing_tenant_id:
        return event
    email = user_attributes.get("email")
    user_pool = event.get("userPoolId")
    username = event.get("userName")
    if not email:
        raise ValueError("Cognito Post Confirmation Signup: Missing email value.")
    tenant_id = str(uuid.uuid4())
    # NOTE: slugs are null at the initialization of the tenant record.
    # no slug keeps the tenant site private (plus i don't need to
    # create an arbitrary slug and ensure it's uniqueness via ddb)
    # this also maintains idempotency if an error pops up when writing to the cognito item
    # then we just have an extra tenant record with no other details so it doesn't matter!
    tenants_table.put_item(
        Item={
            "tenantId": tenant_id,
            "email": email,
        }
    )
    # update cognito token with tenantid.
    cognito.admin_update_user_attributes(
        UserPoolId=user_pool,
        Username=username,
        UserAttributes=[{"Name": "custom:tenant_id", "Value": tenant_id}],
    )
    # cognito continues with it's nonsense.
    return event
