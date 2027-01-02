variable "aws_region" {
  type        = string
  description = "AWS Region to deploy to"
  default     = "eu-central-1"
}

variable "aws_account_id" {
  description = "ID of the AWS account that this root deploys to. The stack reads it from AWS_MANAGEMENT_ACCOUNT_ID."
  type        = string

  validation {
    condition     = can(regex("^[0-9]{12}$", var.aws_account_id))
    error_message = "The account ID must have 12 digits. Set AWS_MANAGEMENT_ACCOUNT_ID to the ID of the Management account."
  }
}

variable "workloads_account_email" {
  description = "Root user email of the Workloads account. Set in secret.auto.tfvars."
  type        = string
}
