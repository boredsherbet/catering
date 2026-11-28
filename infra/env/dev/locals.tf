data "aws_caller_identity" "current" {}
locals {
  account_id = data.aws_caller_identity.current.account_id
  # WARN: part of the stuff i commented out for cloudfront, 
  # this one was giving me a warning that it was unused.
  #
  # alias_records = {
  #   for pair in setproduct([var.domain_name, "*.${var.domain_name}"], ["A", "AAAA"]) :
  #   "${pair[0]}-${pair[1]}" => { name = pair[0], type = pair[1] }
  # }
}
