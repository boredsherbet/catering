module "marketing" {
  source         = "../../../infra/modules/static_site"
  env            = var.env
  project        = var.project
  domain_name    = var.domain_name
  cert_arn       = aws_acm_certificate.cert.arn
  apigw_endpoint = aws_apigatewayv2_api.apigw.api_endpoint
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
  cert_arn       = aws_acm_certificate.cert.arn
  apigw_endpoint = aws_apigatewayv2_api.apigw.api_endpoint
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
  cert_arn       = aws_acm_certificate.cert.arn
  apigw_endpoint = aws_apigatewayv2_api.apigw.api_endpoint
  enable_caching = true
  aliases        = ["app.${var.domain_name}", "portal.${var.domain_name}", "live.${var.domain_name}"]
  name           = "portal"
  account_id     = local.account_id
  zone_id        = aws_route53_zone.main.zone_id
}
# resource "aws_cloudfront_distribution" "cdn_main" {
#   enabled             = true
#   default_root_object = "index.html"
#   aliases             = [var.domain_name, "*.${var.domain_name}"]
#   # Site
#   origin {
#     domain_name              = aws_s3_bucket.frontend_s3.bucket_regional_domain_name
#     origin_id                = "website_frontend"
#     origin_access_control_id = aws_cloudfront_origin_access_control.s3_oac.id
#   }
#
#   default_cache_behavior {
#     target_origin_id       = "s3-frontend"
#     viewer_protocol_policy = "redirect-to-https"
#     allowed_methods        = ["GET", "HEAD", "OPTIONS"]
#     cached_methods         = ["GET", "HEAD"]
#     cache_policy_id        = data.aws_cloudfront_cache_policy.caching_optimized.id
#   }
#   #
#   ordered_cache_behavior {
#     path_pattern           = "/api/*"
#     target_origin_id       = "api-backend"
#     viewer_protocol_policy = "redirect-to-https"
#     allowed_methods        = ["DELETE", "GET", "HEAD", "OPTIONS", "PATCH", "POST", "PUT"]
#     cached_methods         = ["GET", "HEAD"]
#     cache_policy_id        = data.aws_cloudfront_cache_policy.caching_disabled.id
#   }
#
#   restrictions {
#     geo_restriction {
#       restriction_type = "none"
#     }
#   }
#   viewer_certificate {
#     acm_certificate_arn      = aws_acm_certificate.cert.arn
#     ssl_support_method       = "sni-only"
#     minimum_protocol_version = "TLSv1.2_2021"
#   }
#   origin {
#     domain_name = trimprefix(aws_apigatewayv2_api.apigw.api_endpoint, "https://")
#     origin_id   = "api-backend"
#
#     custom_origin_config {
#       http_port              = 80
#       https_port             = 443
#       origin_protocol_policy = "https-only"
#       origin_ssl_protocols   = ["TLSv1.2"]
#     }
#   }
# }
#
#
# resource "aws_cloudfront_origin_access_control" "s3_oac" {
#   name                              = "frontend_oac"
#   origin_access_control_origin_type = "s3"
#   signing_behavior                  = "always"
#   signing_protocol                  = "sigv4"
# }
# # policy imports
# data "aws_cloudfront_cache_policy" "caching_optimized" {
#   name = "Managed-CachingOptimized"
#   # caches everything for max hit rate, best for static files
# }
#
# data "aws_cloudfront_cache_policy" "caching_disabled" {
#   name = "Managed-CachingDisabled"
#   # shared gateway so authenticated comms also through here
# }
# resource "aws_cloudfront_function" "insert_slug_header" {
#   name    = "insert_slug_header"
#   runtime = "cloudfront-js-1.0"
#   comment = "copies subdomain wildcard value into slug header. stops reserved slugs from resolving."
#   publish = true
#   code    = file("./slug_header.js")
# }
