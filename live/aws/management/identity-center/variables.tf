variable "aws_region" {
  type        = string
  description = "AWS Region of the IAM Identity Center instance"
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

variable "management_account_id" {
  description = "ID of the Management account. The stack reads it from the organization root."
  type        = string
}

variable "member_account_ids" {
  description = "IDs of the Member accounts, keyed by account name. The stack reads them from the organization root."
  type        = map(string)
}

variable "administrators_group_name" {
  description = "Display name of the Identity Center group that gets every permission set on every account"
  type        = string
  default     = "Administrators"
}
