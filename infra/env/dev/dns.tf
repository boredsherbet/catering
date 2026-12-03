
# ACM Certification for HTTPS
resource "aws_acm_certificate" "cert" {
  provider                  = aws.us_east_1 # Authoritative (& free) ACM requires us-east-1
  domain_name               = "*.${var.domain_name}"
  subject_alternative_names = [var.domain_name]
  validation_method         = "DNS"
  lifecycle {
    create_before_destroy = true
  }
}
# proving ownership
resource "aws_route53_record" "cert_dns_validation" {
  provider = aws.us_east_1
  for_each = {
    for validation_option in aws_acm_certificate.cert.domain_validation_options :
    validation_option.domain_name => validation_option
  }
  zone_id         = aws_route53_zone.dev_hosted_zone.zone_id
  name            = each.value.resource_record_name
  type            = each.value.resource_record_type
  records         = [each.value.resource_record_value]
  ttl             = 60
  allow_overwrite = true
}

resource "aws_acm_certificate_validation" "cert_validation" {
  provider                = aws.us_east_1
  certificate_arn         = aws_acm_certificate.cert.arn
  validation_record_fqdns = [for r in aws_route53_record.cert_dns_validation : r.fqdn]
}

resource "aws_route53_record" "dns_subdomain_records" {
  for_each = local.alias_records

  zone_id = aws_route53_zone.dev_hosted_zone.zone_id
  name    = each.value.name
  type    = each.value.type

  alias {
    name                   = aws_cloudfront_distribution.cdn_main.domain_name
    zone_id                = aws_cloudfront_distribution.cdn_main.hosted_zone_id
    evaluate_target_health = false
  }
}

resource "aws_route53_record" "cognito_auth" {

  zone_id = aws_route53_zone.dev_hosted_zone.zone_id
  name    = "auth.${var.domain_name}"
  type    = "A"
  alias {
    name                   = aws_cognito_user_pool_domain.main.cloudfront_distribution
    zone_id                = aws_cognito_user_pool_domain.main.cloudfront_distribution_zone_id
    evaluate_target_health = false
  }
}
