# package the lambda
data "archive_file" "lambda_handler_zip" {
  type        = "zip"
  source_dir  = "../../../${var.source_dir}"
  output_path = "${path.module}/.build/${var.function_name}.zip"
}

# primary function block.
resource "aws_lambda_function" "lambda_function" {
  function_name    = var.function_name
  role             = aws_iam_role.lambda_role.arn
  runtime          = var.runtime
  handler          = var.handler
  filename         = data.archive_file.lambda_handler_zip.output_path
  source_code_hash = data.archive_file.lambda_handler_zip.output_base64sha256
  timeout          = 10
  memory_size      = 256
  architectures    = ["x86_64"] # I wouldn't normally add this, but we're pinning to a layer so pin the architecture imo
  # WARN: To keep it language-agnostic i kept the powertools layer out. it needs to be fetched. 
  layers = var.layer_arns
  # powertools does structured logging-- e.g. print->cloudwatch logs, xray setup, and metrics
  depends_on = [aws_cloudwatch_log_group.lambda_logs]
  tracing_config {
    mode = "Active"
  }
  environment {
    variables = merge(var.environment, {
      POWERTOOLS_SERVICE_NAME = var.function_name
      POWERTOOLS_LOG_LEVEL    = "INFO"
    })
  }
}
# IAM permissions.

resource "aws_iam_role" "lambda_role" {
  name               = "${var.project}-${var.env}-${var.function_name}-role"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}
# Basic Set - XRAY, Lambda Basic
resource "aws_iam_role_policy_attachment" "basic_policies" {
  for_each = toset([
    "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole",
    "arn:aws:iam::aws:policy/AWSXRayDaemonWriteAccess",
  ])
  role       = aws_iam_role.lambda_role.name
  policy_arn = each.value
}
resource "aws_iam_role_policy_attachment" "extra_policies" {
  for_each   = toset(var.iam_policies)
  role       = aws_iam_role.lambda_role.name
  policy_arn = each.value
}
resource "aws_cloudwatch_log_group" "lambda_logs" {
  name              = "/aws/lambda/${var.function_name}"
  retention_in_days = 14
}

data "aws_iam_policy_document" "lambda_assume" {
  # assumerole
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}


# NOTE: Lambda can assume relevant roles in execution.

data "aws_iam_policy_document" "assume_tenant_role" {
  # create a policy to assume each assumable role
  count = length(var.assumable_role_arns) > 0 ? 1 : 0
  statement {
    # these roles require additional values in some cases (e.g. tenant_id)
    actions   = ["sts:AssumeRole", "sts:TagSession"]
    resources = var.assumable_role_arns
  }
}

resource "aws_iam_role_policy" "assume_tenant_role_policy_attachment" {
  # attach the policy to the role.
  count  = length(var.assumable_role_arns) > 0 ? 1 : 0
  name   = "assume-tenant-role"
  role   = aws_iam_role.lambda_role.id
  policy = data.aws_iam_policy_document.assume_tenant_role[0].json
}
