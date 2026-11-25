resource "aws_route53_zone" "dev_hosted_zone" {
  name = local.domain_name
  lifecycle {
    prevent_destroy = true
  }
}

output "name_servers" {
  value = aws_route53_zone.dev_hosted_zone.name_servers
}

moved {
  from = aws_route53_zone.dev
  to   = aws_route53_zone.dev_hosted_zone
}
