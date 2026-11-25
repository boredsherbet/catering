terraform {
  required_version = ">= 1.15"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~>5.0"
    }
  }
}
# NOTE: required version I'd like to upgrade to 1.17, but my linter maxes out at 1.15, idk why, shouldn't be breaking anyways.
locals {
  account_id = data.aws_caller_identity.current.account_id
}
provider "aws" {
  region = "us-east-2"
}

# Terraform S3-Native Bootstrap
data "aws_caller_identity" "current" {}

resource "aws_s3_bucket" "tfstate" {
  bucket = "catering-tfstate-${local.account_id}"
  lifecycle {
    prevent_destroy = true
  }
}

# tfstate gets all restrictions, protections & encryptions
resource "aws_s3_bucket_versioning" "tfstate" {
  bucket = aws_s3_bucket.tfstate.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "tfstate" {
  bucket = aws_s3_bucket.tfstate.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "aws:kms"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "tfstate" {
  bucket                  = aws_s3_bucket.tfstate.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# GitHub Actions OIDC Authorization
resource "aws_iam_openid_connect_provider" "oidcprovider" {
  url = "https://token.actions.githubusercontent.com"
  client_id_list = [
    "sts.amazonaws.com",
  ]
}

data "aws_iam_policy_document" "oidc" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.oidcprovider.arn]
    }

    condition {
      test     = "StringEquals"
      values   = ["sts.amazonaws.com"]
      variable = "token.actions.githubusercontent.com:aud"
    }

    condition {
      test     = "StringLike"
      values   = ["repo:boredsherbet/catering:*"]
      variable = "token.actions.githubusercontent.com:sub"
    }
  }
}

resource "aws_iam_role" "github_actions_role" {
  name               = "github_actions_cicd_role"
  assume_role_policy = data.aws_iam_policy_document.oidc.json
}

# Access to most resource administration nonsense (e.g. Lambda APIGW, etc...)
# but notably not billing or IAM stuff.
resource "aws_iam_role_policy_attachment" "power_user" {
  role       = aws_iam_role.github_actions_role.name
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
resource "aws_iam_policy" "cicd_iam_policy" {
  name        = "github-actions-catering-iam"
  description = "IAM Policy for Github Actions. Limits Access to roles and policies with catering-* prefix"
  policy      = data.aws_iam_policy_document.cicd_iam_policy_doc.json
}

resource "aws_iam_role_policy_attachment" "cicd_iam_policy_attachment" {
  role       = aws_iam_role.github_actions_role.name
  policy_arn = aws_iam_policy.cicd_iam_policy.arn
}
