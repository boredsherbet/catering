output "bucket_arn" {
  value = aws_s3_bucket.main.arn
}
output "bucket_id" {
  value = aws_s3_bucket.main.id
}
output "cloudfront_arn" {
  value = aws_cloudfront_distribution.main.arn
}
output "domain_name" {
  value = var.domain_name
}
