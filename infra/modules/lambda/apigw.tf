# add integration, routes, and permission for route invocation

resource "aws_apigatewayv2_integration" "api_integration" {
  api_id                 = var.apigw.id
  integration_type       = "AWS_PROXY"
  integration_uri        = la
  payload_format_version = "2.0"
}

# attach to apigw
resource "aws_apigatewayv2_route" "health" {
  api_id    = aws_apigatewayv2_api.apigw.id
  route_key = "GET /api/health"
  target    = "integrations/${aws_apigatewayv2_integration.api_integration.id}"
}

resource "aws_lambda_permission" "apigw_invoke" {
  statement_id  = "AllowAPIGatewayInvoke"
  action        = "lambda:InvokeFunction"
  function_name = module.health_check.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.apigw.execution_arn}/*/*"
}

