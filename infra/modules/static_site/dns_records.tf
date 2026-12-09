locals {
  alias_records = {
    for pair in setproduct(var.aliases, ["A", "AAAA"]) :
    "${pair[0]}-${pair[1]}" => { name = pair[0], type = pair[1] }
  }
}

resource "aws_route53_record" "dns_subdomain_records" {
  for_each = local.alias_records
  zone_id  = var.zone_id
  name     = each.value.name
  type     = each.value.type

  alias {
    name                   = aws_cloudfront_distribution.main.domain_name
    zone_id                = aws_cloudfront_distribution.main.hosted_zone_id
    evaluate_target_health = false
  }
}
