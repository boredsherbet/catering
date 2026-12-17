
# GitHub Actions OIDC Authorization
resource "aws_iam_openid_connect_provider" "main" {
  url = "https://token.actions.githubusercontent.com"
  client_id_list = [
    "sts.amazonaws.com",
  ]
}

data "aws_iam_policy_document" "oidc" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity", "sts:TagSession", "sts:AssumeRole"]

    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.main.arn]
    }

    condition {
      test     = "StringEquals"
      values   = ["sts.amazonaws.com"]
      variable = "token.actions.githubusercontent.com:aud"
    }

    condition {
      test   = "StringLike"
      values = ["repo:boredsherbet@25784636/catering@1469710788:ref:refs/heads/main:*"]
      # TODO:  need to change this when i add a seperate prod env.
      variable = "token.actions.githubusercontent.com:sub"
    }
  }
}

resource "aws_iam_role" "main" {
  name               = "github_actions_cicd_role"
  assume_role_policy = data.aws_iam_policy_document.oidc.json
}

# Access to most resource administration nonsense (e.g. Lambda APIGW, etc...)
# but notably not billing or IAM stuff.
resource "aws_iam_role_policy_attachment" "power_user" {
  role       = aws_iam_role.main.name
  policy_arn = "arn:aws:iam::aws:policy/PowerUserAccess"
}

# power user access does not allow IAM access, so limited IAM access provided here.
data "aws_iam_policy_document" "cicd_iam_policy_doc" {
  statement {
    sid     = "ManageCateringAppRolesAndPolicies"
    effect  = "Allow"
    actions = ["iam:*"]
    resources = [
      # so it can't manage it's own role, or my admin roles, etc...
      "arn:aws:iam::${local.account_id}:role/catering-*",
      "arn:aws:iam::${local.account_id}:policy/catering-*",
    ]
  }
}
resource "aws_iam_policy" "main" {
  name        = "github-actions-catering-iam"
  description = "IAM Policy for Github Actions. Limits Access to roles and policies with catering-* prefix"
  policy      = data.aws_iam_policy_document.cicd_iam_policy_doc.json
}

resource "aws_iam_role_policy_attachment" "cicd_iam_policy_attachment" {
  role       = aws_iam_role.main.name
  policy_arn = aws_iam_policy.main.arn
}
