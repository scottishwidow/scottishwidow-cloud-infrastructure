variable "aws_account_id" {
  description = "ID of the Management account, which this root deploys to. Set in TF_VAR_aws_account_id."
  type        = string

  validation {
    condition     = can(regex("^[0-9]{12}$", var.aws_account_id))
    error_message = "The account ID must have 12 digits. Set TF_VAR_aws_account_id to the ID of the Management account."
  }
}
