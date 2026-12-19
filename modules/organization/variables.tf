variable "feature_set" {
  description = "Feature set of the organization. `ALL` is required for policies and trusted access."
  type        = string
  default     = "ALL"

  validation {
    condition     = contains(["ALL", "CONSOLIDATED_BILLING"], var.feature_set)
    error_message = "Feature set must be ALL or CONSOLIDATED_BILLING."
  }
}

variable "aws_service_access_principals" {
  description = "Service principals that have trusted access to the organization"
  type        = list(string)
  default     = []
}

variable "enabled_policy_types" {
  description = "Policy types enabled in the organization root"
  type        = list(string)
  default     = []
}

variable "accounts" {
  description = "Member accounts, keyed by a stable name. Do not add the management account. `parent_id` defaults to the organization root."
  type = map(object({
    name      = string
    email     = string
    parent_id = optional(string)
    tags      = optional(map(string), {})
  }))
  default = {}
}
