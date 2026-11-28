import json


def lambda_handler(event, context):
    print("hello cloudwatch")
    return {
        "statusCode": 200,
        "headers": {"content-type": "application/json"},
        "body": json.dumps({"ok": True, "path": event.get("rawPath")}),
    }
