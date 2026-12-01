# i didn't use it before and i don't want to reset everything.
# variable "region" {
#   type    = string
#   default = "us-east-2"
# }

variable "env" {
  type = string
}

variable "project" {
  type = string
}

variable "domain_name" {
  type = string
}

variable "handler" {
  type    = string
  default = "handler.lambda_handler"
}

variable "deletion_protection" {
  type    = bool
  default = true
}
