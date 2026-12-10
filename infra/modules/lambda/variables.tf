variable "function_name" {
  type = string
}

variable "source_dir" {
  type        = string
  description = "path from project root-- e.g. `backend/health_handler`"
}

variable "handler" {
  type        = string
  description = "entrypoint function."
  default     = "handler.lambda_handler"
}

variable "environment" {
  type        = map(string)
  default     = {}
  description = "pass environment variables here."

}

variable "layer_arns" {
  type        = list(string)
  description = "fetch layer arns from ssm parameter store dynamically. "
  default     = []
}

variable "iam_policies" {
  type        = map(string)
  description = "additional policies to add to the lambda"
  default     = {}
}

variable "project" {
  type = string
}

variable "env" {
  type = string
}

variable "runtime" {
  type = string
}

variable "assumable_role_arns" {
  type        = list(string)
  default     = []
  description = "Tenant-scoped roles this Lambda may assume."
}

variable "caller_type" {
  type        = string
  description = "type of the caller e.g. 'cognito'"
}
variable "caller_source_arn" {
  type        = string
  description = "source_arn of the caller."
}
