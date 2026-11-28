# package the lambda
data "archive_file" "api_handler_zip" {
  type        = "zip"
  source_dir  = "${path.module}/../../../backend/api_handler"
  output_path = "${path.module}/build/api_handler.zip"
}

# allow assumerole
data "aws_iam_policy_document" "lambda_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}
#
data "aws_ssm_parameter" "powertools_layer" {
  name = "/aws/service/powertools/python/x86_64/python3.12/latest"
}
# add a handler for the apigw to link back to.
resource "aws_lambda_function" "api_handler" {
  function_name    = "${var.project}-${var.env}-api-handler"
  role             = aws_iam_role.api_handler_role.arn
  runtime          = "python3.12"
  handler          = "handler.lambda_handler"
  filename         = data.archive_file.api_handler_zip.output_path
  source_code_hash = data.archive_file.api_handler_zip.output_base64sha256
  timeout          = 10
  memory_size      = 256
  architectures    = ["x86_64"] # I wouldn't normally add this, but we're pinning to a layer so pin the architecture imo
  layers           = [data.aws_ssm_parameter.powertools_layer.value]
  # powertools does structured logging-- e.g. print->cloudwatch logs, xray setup, and metrics
  depends_on = [aws_cloudwatch_log_group.api_handler_logs]
  tracing_config {
    mode = "Active"
  }
  environment {
    variables = {
      POWERTOOLS_SERVICE_NAME = "${var.env}_api_service"
      POWERTOOLS_LOG_LEVEL    = "INFO"
    }
  }
}

resource "aws_iam_role" "api_handler_role" {
  name               = "${var.project}-${var.env}-api-handler"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

# WARN: I need to better scope this down the line.
resource "aws_iam_role_policy_attachment" "api_handler_policies" {
  for_each = toset([
    "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole",
    "arn:aws:iam::aws:policy/AWSXRayDaemonWriteAccess",
    "arn:aws:iam::aws:policy/AmazonDynamoDBFullAccess",
  ])
  role       = aws_iam_role.api_handler_role.name
  policy_arn = each.value
}

# i don't really have a reason to keep logs that long, and cloudwatch charges me.
resource "aws_cloudwatch_log_group" "api_handler_logs" {
  name              = "/aws/lambda/${var.project}-${var.env}-api-handler"
  retention_in_days = 14
}
# powertools layer
