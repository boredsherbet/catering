output "arn" {
  value = aws_lambda_function.main.arn
}
output "invoke_arn" {
  value = aws_lambda_function.main.invoke_arn
}
output "function_name" {
  value = aws_lambda_function.main.function_name
}
output "role_arn" {
  value = aws_iam_role.main.arn
}
output "role_name" {
  value = aws_iam_role.main.name
}
output "log_group_name" {
  value = aws_cloudwatch_log_group.main.name
}
