# policies to be assumed by lambdas allowing them scoped access to DDB Tables.
data "aws_iam_policy_document" "owner" {
  statement { # menu: full edit, no DeleteItem (delete via TTL)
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
      values   = ["business_name", "timezone", "leadTimeHours", "cancellationCutoffHours", "minimumOrderAmount", "contactEmail", "site_logo_url", "site_color", "site_secondary_color", "pickup_hours", "delivery_available"]
    }
  }

  statement { # orders: read + update, no Put/Delete. Includes fulfillmentTime & statusFulfillment
    actions = ["dynamodb:GetItem", "dynamodb:Query", "dynamodb:BatchGetItem",
    "dynamodb:UpdateItem"]
    resources = [aws_dynamodb_table.orders.arn, "${aws_dynamodb_table.orders.arn}/index/byFulfillment", "${aws_dynamodb_table.orders.arn}/index/byStatusFulfillment"]
    condition {
      test     = "ForAllValues:StringEquals"
      variable = "dynamodb:LeadingKeys"
      values   = ["$${aws:PrincipalTag/tenant_id}"]
    }
  }
}

data "aws_iam_policy_document" "customer" {

  statement { # slug lookup + public menu. No tenant tag; leading key is slug.
    actions   = ["dynamodb:Query"]
    resources = ["${aws_dynamodb_table.tenants.arn}/index/bySlug"]
  }
  statement { # menu read
    actions   = ["dynamodb:Query", "dynamodb:GetItem", "dynamodb:BatchGetItem"]
    resources = [aws_dynamodb_table.menu.arn]
  }

  statement { # orders: create (submit), read, no multi-record access

    # WARN: put calls can update and bypass update restrictions.
    # use conditional writes only. no iam check available for this.
    # access must be restricted by bearer token or something.
    # enforcement RELIES on applictaion layer

    actions   = ["dynamodb:GetItem", "dynamodb:PutItem"]
    resources = [aws_dynamodb_table.orders.arn]
  }

  statement { # orders: update only lifecycle/TTL attributes (e.g. setting TTL)

    # WARN: customer access must be restricted by the bearer token or smthn
    # removed tenant scoping here, enforcement RELIES on application layer.

    actions   = ["dynamodb:UpdateItem"]
    resources = [aws_dynamodb_table.orders.arn]
    condition {
      test     = "ForAllValues:StringEquals"
      variable = "dynamodb:Attributes"
      values   = ["expiresAt", "status", "updatedAt"]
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
    actions   = ["dynamodb:Query", "dynamodb:PutItem", "dynamodb:UpdateItem"]
    resources = [aws_dynamodb_table.tenants.arn, "${aws_dynamodb_table.tenants.arn}/index/bySlug"]
  }
}

data "aws_iam_policy_document" "slug_claim" {
  # Ownership is enforced by transaction condition expressions, not IAM leading keys.
  # The key is slug, not tenantId, so dynamodb:LeadingKeys does not apply.
  statement {
    actions   = ["dynamodb:PutItem", "dynamodb:DeleteItem"]
    resources = [aws_dynamodb_table.slug_claim.arn]
    condition {
      test     = "ForAnyValue:StringEquals"
      variable = "dynamodb:EnclosingOperation"
      values   = ["TransactWriteItems"]
    }
  }

  # Tenant slug update performed inside the same claim transaction.
  # Here the key is tenantId, so dynamodb:LeadingKeys applies.
  statement {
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
      values   = ["slug"]
    }
    condition {
      test     = "ForAnyValue:StringEquals"
      variable = "dynamodb:EnclosingOperation"
      values   = ["TransactWriteItems"]
    }
  }
}
