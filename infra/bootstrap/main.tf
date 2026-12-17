terraform {
  required_version = ">= 1.15"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~>6.0"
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
