locals {
  tenant_scoped_policies = [
    { name = "owner", policy = data.aws_iam_policy_document.owner.json, role_arn = module.health_check.role_arn },
    { name = "customer", policy = data.aws_iam_policy_document.customer.json, role_arn = module.health_check.role_arn },
    { name = "stripe", policy = data.aws_iam_policy_document.stripe.json, role_arn = module.health_check.role_arn },
    { name = "signup", policy = data.aws_iam_policy_document.signup.json, role_arn = module.health_check.role_arn },
  ]
  tenant_scope_map = { for policy in local.tenant_scoped_policies : policy.name => policy }
}

# TODO: replace with specific assume for each one.
data "aws_iam_policy_document" "ddb_trust_policies" {
  # i trust this resource to assume whatever i apply this to.
  for_each = local.tenant_scope_map
  statement {
    actions = ["sts:AssumeRole", "sts:TagSession"]
    principals {
      type        = "AWS"
      identifiers = [each.value.role_arn]
    }
  }
}
resource "aws_iam_role" "tenant_scoped_roles" {
  # i create a role that can be accessed by whatever the policy permits
  for_each           = local.tenant_scope_map
  name               = "${var.project}-${var.env}-${each.key}-role"
  assume_role_policy = data.aws_iam_policy_document.ddb_trust_policies[each.key].json
}

resource "aws_iam_role_policy" "tenant_scoped_role_policy_attachement" {
  for_each = local.tenant_scope_map
  name     = "${each.key}-permissions"
  role     = aws_iam_role.tenant_scoped_roles[each.key].id
  policy   = each.value.policy
}


#------------------------------------------------
######              POLICIES               #####
#------------------------------------------------

data "aws_iam_policy_document" "owner" {
  statement { # menu: full edit, no DeleteItem (preserve cart integrity)
    actions = ["dynamodb:GetItem", "dynamodb:Query", "dynamodb:BatchGetItem",
    "dynamodb:PutItem", "dynamodb:UpdateItem"]
    resources = [aws_dynamodb_table.menu.arn]
    condition {
      test     = "ForAllValues:StringEquals"
      variable = "dynamodb:LeadingKeys"
      values   = ["$${aws:PrincipalTag/tenant_id}"]
    }
  }

  statement { # tenants: read their item
    actions   = ["dynamodb:GetItem"]
    resources = [aws_dynamodb_table.tenants.arn]
    condition {
      test     = "ForAllValues:StringEquals"
      variable = "dynamodb:LeadingKeys"
      values   = ["$${aws:PrincipalTag/tenant_id}"]
    }
  }

  statement { # tenants: update only settings attributes
    actions   = ["dynamodb:UpdateItem"]
    resources = [aws_dynamodb_table.tenants.arn]
    condition {
      test     = "ForAllValues:StringEquals"
      variable = "dynamodb:LeadingKeys"
      values   = ["$${aws:PrincipalTag/tenant_id}"]
    }
    condition {
      test     = "ForAllValues:StringEquals"
      variable = "dynamodb:Attributes"
      values   = ["name", "timezone", "leadTimeHours", "cancellationCutoffHours"]
    }
  }

  statement { # orders: read + update, no Put/Delete. Includes fulfillmentTime & statusFulfillment
    actions = ["dynamodb:GetItem", "dynamodb:Query", "dynamodb:BatchGetItem",
    "dynamodb:UpdateItem"]
    resources = [aws_dynamodb_table.orders.arn, "${aws_dynamodb_table.orders.arn}/index/fulfillmentTime", "${aws_dynamodb_table.orders.arn}/index/statusFulfillment"]
    condition {
      test     = "ForAllValues:StringEquals"
      variable = "dynamodb:LeadingKeys"
      values   = ["$${aws:PrincipalTag/tenant_id}"]
    }
  }

}

data "aws_iam_policy_document" "customer" {
  statement { # menu: read
    actions   = ["dynamodb:GetItem", "dynamodb:Query", "dynamodb:BatchGetItem"]
    resources = [aws_dynamodb_table.menu.arn]
    condition {
      test     = "ForAllValues:StringEquals"
      variable = "dynamodb:LeadingKeys"
      values   = ["$${aws:PrincipalTag/tenant_id}"]
    }
  }

  statement { # carts: get, put, update, delete. no multi-record access
    actions = ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem",
    "dynamodb:DeleteItem"]
    resources = [aws_dynamodb_table.carts.arn]
    condition {
      # this is never queried with limits, so leading key can be specified here.
      test     = "ForAllValues:StringEquals"
      variable = "dynamodb:LeadingKeys"
      values   = ["$${aws:PrincipalTag/tenant_id}#$${aws:PrincipalTag/cart_id}"]
    }
  }

  statement { # orders: create (submit), read/update (cancel + edit links)

    # WARN: customer has IAM access scoped to the TENANT, not to the order
    # TODO: add a test that ensures the lambda will not allow access to other orders.

    actions   = ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem"]
    resources = [aws_dynamodb_table.orders.arn]
    condition {
      test     = "ForAllValues:StringEquals"
      variable = "dynamodb:LeadingKeys"
      values   = ["$${aws:PrincipalTag/tenant_id}"]
    }
  }
}

data "aws_iam_policy_document" "stripe" {
  statement { # orders: confirm payment
    actions   = ["dynamodb:GetItem", "dynamodb:UpdateItem"]
    resources = [aws_dynamodb_table.orders.arn]
    condition {
      test     = "ForAllValues:StringEquals"
      variable = "dynamodb:LeadingKeys"
      values   = ["$${aws:PrincipalTag/tenant_id}"]
    }
  }

  statement { # tenants: stripeAccountId check
    actions   = ["dynamodb:GetItem"]
    resources = [aws_dynamodb_table.tenants.arn]
    condition {
      test     = "ForAllValues:StringEquals"
      variable = "dynamodb:LeadingKeys"
      values   = ["$${aws:PrincipalTag/tenant_id}"]
    }
  }
}


data "aws_iam_policy_document" "signup" {
  statement {
    actions   = ["dynamodb:GetItem", "dynamodb:Query", "dynamodb:PutItem", "dynamodb:UpdateItem"]
    resources = [aws_dynamodb_table.tenants.arn]
    condition {
      test     = "ForAllValues:StringEquals"
      variable = "dynamodb:LeadingKeys"
      values   = ["$${aws:PrincipalTag/tenant_id}"]
    }
  }
}

data "aws_iam_policy_document" "enable_fetch_tenant" {
  # for cloudfront function
  statement { # slug lookup + public menu. No tenant tag; leading key is slug.
    actions   = ["dynamodb:Query"]
    resources = ["${aws_dynamodb_table.tenants.arn}/index/bySlug"]
  }
  statement {
    actions   = ["dynamodb:Query", "dynamodb:GetItem"]
    resources = [aws_dynamodb_table.menu.arn]
  }
}

# TODO: decided to leave this for later? order reminder, cart reminder
# data "aws_iam_policy_document" "cart_reminder_service" {
#   statement {
#     actions   = ["dynamodb:Query"]
#     resources = ["${aws_dynamodb_table.carts.arn}/index/byReminderStage"]
#   }
#   statement {
#     actions   = ["dynamodb:GetItem", "dynamodb:UpdateItem"]
#     resources = [aws_dynamodb_table.carts.arn]
#   }
# }
