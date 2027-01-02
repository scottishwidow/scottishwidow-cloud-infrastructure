variable "aws_region" {
  type        = string
  description = "AWS Region to deploy to"
  default     = "eu-central-1"
}

variable "workloads_account_email" {
  description = "Root user email of the Workloads account. Set in secret.auto.tfvars."
  type        = string
}
