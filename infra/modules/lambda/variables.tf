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
  type        = list(string)
  description = "additional managed roles to attach to the lambda."
  default     = []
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

