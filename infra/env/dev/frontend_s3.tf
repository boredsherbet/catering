# S3 bucket for frontend react assets.

# NOTE: since this bucket is mostly just code files, 
# it's not heavy enough to justify prevent_destroy or versioning, 
# given code is hosted on github anyways.

resource "aws_s3_bucket" "frontend_s3" {
  bucket = "catering-frontend_s3-${local.account_id}"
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
