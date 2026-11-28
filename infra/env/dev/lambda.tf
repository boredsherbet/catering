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

  depends_on = [aws_cloudwatch_log_group.api_handler_logs]
}

resource "aws_iam_role" "api_handler_role" {
  name               = "${var.project}-${var.env}-api-handler"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

resource "aws_iam_role_policy_attachment" "api_handler_logs" {
  role       = aws_iam_role.api_handler_role.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

# i don't really have a reason to keep logs that long, and cloudwatch charges me.
resource "aws_cloudwatch_log_group" "api_handler_logs" {
  name              = "/aws/lambda/${var.project}-${var.env}-api-handler"
  retention_in_days = 14
}
