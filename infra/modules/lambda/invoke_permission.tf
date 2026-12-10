resource "aws_lambda_permission" "apigw_invoke" {
  count         = (var.caller_type == "apigw") ? 1 : 0
  statement_id  = "AllowAPIGatewayInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.lambda_function.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = var.caller_source_arn
}

resource "aws_lambda_permission" "cognito_post_confirm_invoke" {
  count         = (var.caller_type == "cognito") ? 1 : 0
  statement_id  = "AllowCognitoInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.lambda_function.function_name
  principal     = "cognito-idp.amazonaws.com"
  source_arn    = var.caller_source_arn
}

