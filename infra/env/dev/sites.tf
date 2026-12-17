module "marketing" {
  source         = "../../../infra/modules/static_site"
  env            = var.env
  project        = var.project
  domain_name    = var.domain_name
  cert_arn       = aws_acm_certificate.main.arn
  apigw_endpoint = aws_apigatewayv2_api.main.api_endpoint
  enable_caching = true
  aliases        = ["www.${var.domain_name}", var.domain_name]
  name           = "marketing"
  account_id     = local.account_id
  zone_id        = aws_route53_zone.main.zone_id
}
module "tenant_application" {
  source         = "../../../infra/modules/static_site"
  env            = var.env
  project        = var.project
  domain_name    = var.domain_name
  cert_arn       = aws_acm_certificate.main.arn
  apigw_endpoint = aws_apigatewayv2_api.main.api_endpoint
  enable_caching = true
  aliases        = ["*.${var.domain_name}"]
  name           = "tenant"
  account_id     = local.account_id
  zone_id        = aws_route53_zone.main.zone_id
}
module "tenant_portal" {
  source         = "../../../infra/modules/static_site"
  env            = var.env
  project        = var.project
  domain_name    = var.domain_name
  cert_arn       = aws_acm_certificate.main.arn
  apigw_endpoint = aws_apigatewayv2_api.main.api_endpoint
  enable_caching = true
  aliases        = ["app.${var.domain_name}", "portal.${var.domain_name}", "live.${var.domain_name}"]
  name           = "portal"
  account_id     = local.account_id
  zone_id        = aws_route53_zone.main.zone_id
}
