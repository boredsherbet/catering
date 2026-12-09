variable "env" {
  type = string
}

variable "project" {
  type = string
}

variable "domain_name" {
  type        = string
  description = "base domain name passthrough."
}

variable "cert_arn" {
  type        = string
  description = "ARN for the ACM certificate associated with the primary domain (e.g. domain_name.com)"
}

variable "apigw_endpoint" {
  type        = string
  default     = null
  description = "apigw endpoint, no cors necessary. straps to /api/* route on all urls. do not trim `http://` prefix. Without an API endpoint designated, the api will not be available from this domain."
}

variable "enable_caching" {
  type        = bool
  description = "False to disable caching, true to enable caching."
}

variable "aliases" {
  type        = list(string)
  description = "list of domain_name aliases for this record."
}

variable "name" {
  type = string
}
variable "account_id" {
  type        = string
  description = "passthrough account_id from calleridentity at applytime"
}
variable "zone_id" {
  type        = string
  description = "route 53 hosted zone id for mounting cloudfront distribution."
}
