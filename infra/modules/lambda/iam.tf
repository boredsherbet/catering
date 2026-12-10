data "aws_iam_policy_document" "assume_tenant_role" {
  # create a policy to assume each assumable role
  count = length(var.assumable_role_arns) > 0 ? 1 : 0
  statement {
    # these roles require additional values in some cases (e.g. tenant_id)
    actions   = ["sts:AssumeRole", "sts:TagSession"]
    resources = var.assumable_role_arns
  }
}

resource "aws_iam_role_policy" "assume_tenant_role_policy_attachment" {
  # attach the policy to the role.
  count  = length(var.assumable_role_arns) > 0 ? 1 : 0
  name   = "assume-tenant-role"
  role   = aws_iam_role.lambda_role.id
  policy = data.aws_iam_policy_document.assume_tenant_role[0].json
}

resource "aws_iam_role_policy_attachment" "extra_policies" {
  for_each   = var.iam_policies
  role       = aws_iam_role.lambda_role.name
  policy_arn = each.value
}

# Basic Set - XRAY, Lambda Basic
resource "aws_iam_role_policy_attachment" "basic_policies" {
  for_each = toset([
    "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole",
    "arn:aws:iam::aws:policy/AWSXRayDaemonWriteAccess",
  ])
  role       = aws_iam_role.lambda_role.name
  policy_arn = each.value
}
