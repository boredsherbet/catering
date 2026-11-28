# S3 bucket for frontend react assets.

# NOTE: since this bucket is mostly just code files, 
# it's not heavy enough to justify prevent_destroy or versioning, 
# given code is hosted on github anyways.

resource "aws_s3_bucket" "frontend_s3" {
  bucket = "${var.project}-frontend-s3-${local.account_id}"
}

resource "aws_s3_bucket_server_side_encryption_configuration" "frontend_s3_encryption" {
  bucket = aws_s3_bucket.frontend_s3.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256" # avoiding kms so i don't have to pay for it here.
    }
  }
}

# OAC thorugh cloudfront, so BPA.
resource "aws_s3_bucket_public_access_block" "frontend_s3_bpa" {
  bucket                  = aws_s3_bucket.frontend_s3.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# WARN: commented out to work on stuff while AWS reviews my account.
# (can't create cloudfront distributions yet)

# data "aws_iam_policy_document" "frontend_s3_policy" {
#   statement {
#     sid       = "AllowCloudFrontOAC"
#     actions   = ["s3:GetObject"]
#     resources = ["${aws_s3_bucket.frontend_s3.arn}/*"]
#
#     principals {
#       type        = "Service"
#       identifiers = ["cloudfront.amazonaws.com"]
#     }
#
#     condition {
#       test     = "StringEquals"
#       variable = "AWS:SourceArn"
#       values   = [aws_cloudfront_distribution.cdn_main.arn]
#     }
#   }
# }
#
# resource "aws_s3_bucket_policy" "frontend_s3_policy" {
#   bucket = aws_s3_bucket.frontend_s3.id
#   policy = data.aws_iam_policy_document.frontend_s3_policy.json
# }
