variable "instance_arn" {
  description = "ARN of the IAM Identity Center instance"
  type        = string
}

variable "permission_sets" {
  description = "Permission sets, keyed by permission set name"
  type = map(object({
    description         = optional(string)
    session_duration    = optional(string, "PT8H")
    managed_policy_arns = optional(list(string), [])
    tags                = optional(map(string), {})
  }))
  default = {}
}

variable "group_account_assignments" {
  description = "Assignments of a permission set to a group on an AWS account. The map key is a stable name for the assignment."
  type = map(object({
    group_id       = string
    permission_set = string
    account_id     = string
  }))
  default = {}

  validation {
    condition     = alltrue([for assignment in values(var.group_account_assignments) : contains(keys(var.permission_sets), assignment.permission_set)])
    error_message = "Each assignment must name a permission set in var.permission_sets."
  }
}
