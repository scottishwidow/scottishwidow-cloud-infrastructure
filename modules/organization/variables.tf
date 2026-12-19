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
  description = "Member accounts in the organization root, keyed by account name. Do not add the Management account."
  type = map(object({
    email = string
    tags  = optional(map(string), {})
  }))
  default = {}
}
