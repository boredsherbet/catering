# declaring the roles to be assumed by the lambdas IN EXECUTION for scoped DDB access.

locals {
  tenant_scoped_policies = [
    { name = "owner", policy = data.aws_iam_policy_document.owner.json, role_arn = module.health_check.role_arn },
    # { name = "customer", policy = data.aws_iam_policy_document.customer.json, role_arn = module.health_check.role_arn },
    { name = "stripe", policy = data.aws_iam_policy_document.stripe.json, role_arn = module.health_check.role_arn },
    # { name = "signup", policy = data.aws_iam_policy_document.signup.json, role_arn = module.health_check.role_arn },
  ]
  tenant_scope_map = { for policy in local.tenant_scoped_policies : policy.name => policy }
}
# trust policy-- the 
data "aws_iam_policy_document" "ddb_trust_policies" {
  for_each = local.tenant_scope_map
  statement {
    actions = ["sts:AssumeRole", "sts:TagSession"]
    principals {
      type        = "AWS"
      identifiers = [each.value.role_arn]
      # speicied lambda's assumerole can assume whatever this policy attached to
    }
  }
}

# create roles with these IAM policies
resource "aws_iam_role" "tenant_scoped_roles" {
  # NOTE: this is the role that the lambda can assume to get access
  for_each           = local.tenant_scope_map
  name               = "${var.project}-${var.env}-${each.key}-role"
  assume_role_policy = data.aws_iam_policy_document.ddb_trust_policies[each.key].json
}

# create a role that utilizes that trust.
resource "aws_iam_role_policy" "tenant_scoped_role_policy_attachement" {
  # NOTE: the lambda can assume the role.
  for_each = local.tenant_scope_map
  name     = "${each.key}-permissions"
  # speicied lambda's assumerole can assume THIS role
  role   = aws_iam_role.tenant_scoped_roles[each.key].id
  policy = each.value.policy
}

