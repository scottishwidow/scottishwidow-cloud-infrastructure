variable "aws_region" {
  type        = string
  description = "AWS Region of the IAM Identity Center instance"
  default     = "eu-central-1"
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
