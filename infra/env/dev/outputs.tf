
output "api_endpoint" {
  value = aws_apigatewayv2_api.apigw.api_endpoint
}
output "login_page" {
  value = "https://auth.dev.momandpopcater.com/login?client_id=${aws_cognito_user_pool_client.web.id}&response_type=code&scope=openid+email+profile&redirect_uri=https://dev.momandpopcater.com/auth/callback"
}
output "domain_name" {
  value = var.domain_name
}
output "user_pool_id" {
  value = aws_cognito_user_pool.main.id
}
output "client_id" {
  value = aws_cognito_user_pool_client.web.id
}

output "menu_table_name" {
  value = aws_dynamodb_table.menu.name
}
output "tenants_table_name" {
  value = aws_dynamodb_table.carts.name
}
output "orders_table_name" {
  value = aws_dynamodb_table.tenants.name
}
output "carts_table_name" {
  value = aws_dynamodb_table.orders.name
}
