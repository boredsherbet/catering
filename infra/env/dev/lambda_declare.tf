# uses roles in lambda_roles.tf
data "aws_ssm_parameter" "python_powertools_layer" {
  name = "/aws/service/powertools/python/x86_64/python3.12/latest"
}
module "health_check" {
  source            = "../../../infra/modules/lambda/"
  function_name     = "health"
  runtime           = "python3.12"
  env               = var.env
  project           = var.project
  source_dir        = "backend/api_handler"
  layer_arns        = [data.aws_ssm_parameter.python_powertools_layer.value]
  session_tag_key   = ""
  caller_type       = "apigw"
  caller_source_arn = aws_apigatewayv2_api.main.execution_arn
}

module "owner" {
  source        = "../../../infra/modules/lambda/"
  function_name = "owner_api"
  runtime       = "python3.12"
  env           = var.env
  project       = var.project
  source_dir    = "backend"
  handler       = "owner.handler.lambda_handler"
  layer_arns    = [data.aws_ssm_parameter.python_powertools_layer.value]
  # pass here roles from lambda_roles.tf
  assumable_role_arns = [
    aws_iam_role.tenant_scoped_roles["owner"].arn,
    aws_iam_role.tenant_scoped_roles["slug_claim"].arn,
  ]
  # name of the session tag set on assume-role; must match aws:PrincipalTag/<key> in lambda_policies.tf
  session_tag_key = "tenant_id"
  # pass the role arn to the lambda so it can actually see it.
  environment = {
    TENANT_ROLE_ARN       = aws_iam_role.tenant_scoped_roles["owner"].arn
    MENU_TABLE_NAME       = aws_dynamodb_table.menu.name
    MENU_HASH_KEY         = aws_dynamodb_table.menu.hash_key
    MENU_RANGE_KEY        = aws_dynamodb_table.menu.range_key
    TENANT_TABLE_NAME     = aws_dynamodb_table.tenants.name
    ORDER_TABLE_NAME      = aws_dynamodb_table.orders.name
    SLUG_CLAIM_ROLE_ARN   = aws_iam_role.tenant_scoped_roles["slug_claim"].arn
    SLUG_CLAIM_TABLE_NAME = aws_dynamodb_table.slug_claim.name
  }
  caller_type       = "apigw"
  caller_source_arn = aws_apigatewayv2_api.main.execution_arn
}
resource "aws_iam_policy" "customer" {
  name   = "${var.project}-${var.env}-customer-data-access"
  policy = data.aws_iam_policy_document.customer.json
}

module "customer" {
  # Create order, read menu.
  source        = "../../../infra/modules/lambda/"
  function_name = "customer_api"
  runtime       = "python3.12"
  env           = var.env
  project       = var.project
  source_dir    = "backend"
  handler       = "customer.handler.lambda_handler"
  layer_arns    = [data.aws_ssm_parameter.python_powertools_layer.value]
  iam_policies = {
    # the keys are arbitrary-- we won't refer to them at all.
    customer_lambda_data_access = aws_iam_policy.customer.arn
  }
  environment = {
    MENU_TABLE_NAME   = aws_dynamodb_table.menu.name
    MENU_HASH_KEY     = aws_dynamodb_table.menu.hash_key
    MENU_RANGE_KEY    = aws_dynamodb_table.menu.range_key
    TENANT_TABLE_NAME = aws_dynamodb_table.tenants.name
    ORDER_TABLE_NAME  = aws_dynamodb_table.orders.name
  }
  session_tag_key   = ""
  caller_type       = "apigw"
  caller_source_arn = aws_apigatewayv2_api.main.execution_arn
}

resource "aws_iam_policy" "signup" {
  name   = "${var.project}-${var.env}-signup-policy"
  policy = data.aws_iam_policy_document.signup.json
}

module "signup" {
  # Cognito post-confirmation trigger: creates the tenant record and sets custom:tenant_id.
  source        = "../../../infra/modules/lambda/"
  function_name = "signup"
  runtime       = "python3.12"
  env           = var.env
  project       = var.project
  source_dir    = "backend/signup"
  layer_arns    = [data.aws_ssm_parameter.python_powertools_layer.value]
  iam_policies = {
    # the keys are arbitrary-- we won't refer to them at all.
    signup_lambda_data_access = aws_iam_policy.signup.arn
  }
  environment = {
    TENANT_TABLE_NAME = aws_dynamodb_table.tenants.name
  }
  session_tag_key   = ""
  caller_type       = "cognito"
  caller_source_arn = aws_cognito_user_pool.main.arn
}
