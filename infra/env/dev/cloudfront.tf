# WARN: whole file is commented out to work on stuff while AWS reviews my account.
# (can't create cloudfront distributions yet)
#
# resource "aws_cloudfront_distribution" "cdn_main" {
#   enabled             = true
#   default_root_object = "index.html"
#   aliases             = [var.domain_name, "*.${var.domain_name}"]
#   # S3 Frontend Origin
#   origin {
#     domain_name              = aws_s3_bucket.frontend_s3.bucket_regional_domain_name
#     origin_id                = "s3-frontend"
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
#   # ordered_cache_behavior {
#   #   path_pattern           = "/api/*"
#   #   target_origin_id       = "api-backend"
#   #   viewer_protocol_policy = "redirect-to-https"
#   #   allowed_methods        = ["DELETE", "GET", "HEAD", "OPTIONS", "PATCH", "POST", "PUT"]
#   #   cached_methods         = ["GET", "HEAD"]
#   #   cache_policy_id        = data.aws_cloudfront_cache_policy.caching_disabled.id
#   # }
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
# }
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
