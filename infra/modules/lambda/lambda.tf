# package the lambda
data "archive_file" "lambda_handler_zip" {
  type        = "zip"
  source_dir  = "../../../${var.source_dir}"
  output_path = "${path.module}/.build/${var.function_name}.zip"
  excludes = [
    "venv",
    ".venv",
    "env",
    "ENV",
    "**/__pycache__",
    "**/*.py[cod]",
    ".git",
    "**/.git",
    "**/.env",
    "**/.env.*",
    "**/*.egg-info",
    "**/.pytest_cache",
    "**/.mypy_cache",
    "**/.ruff_cache",
  ]
}

# primary function block.
resource "aws_lambda_function" "main" {
  function_name    = var.function_name
  role             = aws_iam_role.main.arn
  runtime          = var.runtime
  handler          = var.handler
  filename         = data.archive_file.lambda_handler_zip.output_path
  source_code_hash = data.archive_file.lambda_handler_zip.output_base64sha256
  timeout          = 10
  memory_size      = 256
  architectures    = ["x86_64"] # I wouldn't normally add this, but we're pinning to a layer so pin the architecture imo
  # NOTE: To keep it language-agnostic i kept the powertools layer out. it needs to be fetched.
  layers = var.layer_arns
  # powertools does structured logging-- e.g. print->cloudwatch logs, xray setup, and metrics
  depends_on = [aws_cloudwatch_log_group.main]
  tracing_config {
    mode = "Active"
  }
  environment {
    variables = merge(var.environment, {
      POWERTOOLS_SERVICE_NAME = var.function_name
      POWERTOOLS_LOG_LEVEL    = "INFO"
      SESSION_TAG_KEY         = var.session_tag_key
    })
  }
}

resource "aws_cloudwatch_log_group" "main" {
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

resource "aws_iam_role" "main" {
  name               = "${var.project}-${var.env}-${var.function_name}-role"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}
