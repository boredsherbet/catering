# uses roles in lambda_roles.tf
data "aws_ssm_parameter" "python_powertools_layer" {
  name = "/aws/service/powertools/python/x86_64/python3.12/latest"
}
module "health_check" {
  source        = "../../../infra/modules/lambda/"
  function_name = "health"
  runtime       = "python3.12"
  env           = var.env
  project       = var.project
  source_dir    = "backend/api_handler"
  layer_arns    = [data.aws_ssm_parameter.python_powertools_layer.value]
}

module "owner" {
  source        = "../../../infra/modules/lambda/"
  function_name = "owner_api"
  runtime       = "python3.12"
  env           = var.env
  project       = var.project
  source_dir    = "backend/owner"
  layer_arns    = [data.aws_ssm_parameter.python_powertools_layer.value]
  # pass here roles from lambda_roles.tf
  assumable_role_arns = [aws_iam_role.tenant_scoped_roles["owner"].arn]
  # pass the role arn to the lambda so it can actually see it.
  environment = {
    TENANT_ROLE_ARN   = aws_iam_role.tenant_scoped_roles["owner"].arn
    MENU_TABLE_NAME   = aws_dynamodb_table.menu.name
    TENANT_TABLE_NAME = aws_dynamodb_table.tenants.name
    ORDERS_TABLE_NAME = aws_dynamodb_table.orders.name
  }
}
resource "aws_iam_policy" "customer" {
  name   = "${var.project}-${var.env}-customer-data-access"
  policy = data.aws_iam_policy_document.customer.json
}

module "customer" {
  # CRU cart, create order, read menu.
  source        = "../../../infra/modules/lambda/"
  function_name = "customer_api"
  runtime       = "python3.12"
  env           = var.env
  project       = var.project
  source_dir    = "backend/customer"
  layer_arns    = [data.aws_ssm_parameter.python_powertools_layer.value]
  iam_policies  = [aws_iam_policy.customer.arn]
  environment = {
    MENU_TABLE_NAME   = aws_dynamodb_table.menu.name
    TENANT_TABLE_NAME = aws_dynamodb_table.tenants.name
    CART_TABLE_NAME   = aws_dynamodb_table.carts.name
    ORDERS_TABLE_NAME = aws_dynamodb_table.orders.name
  }
}

