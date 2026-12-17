# instantiate apigw
resource "aws_apigatewayv2_api" "main" {
  name          = "${var.project}-${var.env}-api"
  protocol_type = "HTTP"
}
resource "aws_apigatewayv2_stage" "default" {
  api_id      = aws_apigatewayv2_api.main.id
  name        = "$default"
  auto_deploy = true
}

# health check integration
resource "aws_apigatewayv2_integration" "health_integration" {
  api_id                 = aws_apigatewayv2_api.main.id
  integration_type       = "AWS_PROXY"
  integration_uri        = module.health_check.invoke_arn
  payload_format_version = "2.0"
}
resource "aws_apigatewayv2_route" "health_route" {
  api_id    = aws_apigatewayv2_api.main.id
  route_key = "GET /api/health"
  target    = "integrations/${aws_apigatewayv2_integration.health_integration.id}"
}

resource "aws_apigatewayv2_authorizer" "owner_jwt" {
  api_id           = aws_apigatewayv2_api.main.id
  name             = "owner-jwt"
  authorizer_type  = "JWT"
  identity_sources = ["$request.header.Authorization"]

  jwt_configuration {
    issuer   = "https://${aws_cognito_user_pool.main.endpoint}"
    audience = [aws_cognito_user_pool_client.web.id]
  }
}

# owner integration
resource "aws_apigatewayv2_integration" "owner_integration" {
  api_id                 = aws_apigatewayv2_api.main.id
  integration_type       = "AWS_PROXY"
  integration_uri        = module.owner.invoke_arn
  payload_format_version = "2.0"
}
resource "aws_apigatewayv2_route" "owner_route" {
  api_id             = aws_apigatewayv2_api.main.id
  route_key          = "ANY /api/owner/{proxy+}"
  target             = "integrations/${aws_apigatewayv2_integration.owner_integration.id}"
  authorization_type = "JWT"
  authorizer_id      = aws_apigatewayv2_authorizer.owner_jwt.id
}

# cusotmer integration

resource "aws_apigatewayv2_integration" "customer_integration" {
  api_id                 = aws_apigatewayv2_api.main.id
  integration_type       = "AWS_PROXY"
  integration_uri        = module.customer.invoke_arn
  payload_format_version = "2.0"
}
resource "aws_apigatewayv2_route" "customer_route" {
  api_id    = aws_apigatewayv2_api.main.id
  route_key = "ANY /api/customer/{proxy+}"
  target    = "integrations/${aws_apigatewayv2_integration.customer_integration.id}"
}
