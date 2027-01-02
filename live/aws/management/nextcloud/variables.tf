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

variable "tags" {
  description = "Tags applied to all resources in this environment"
  type        = map(string)
  default = {
    env        = "management"
    management = "terraform"
    Name       = "scottishwidow"
  }
}

variable "next_cloud_instance_name" {
  description = "Name tag for the Nextcloud EC2 instance"
  type        = string
  default     = "nextcloud"
}

variable "next_cloud_instance_type" {
  description = "EC2 instance type for the Nextcloud server (Graviton/arm64 — must match the arm64 AMI in data.tf)"
  type        = string
  default     = "t4g.small"
}

variable "next_cloud_image_id" {
  description = "ID of the arm64 AMI that the Nextcloud instance starts from, for a restore. Null selects the Canonical image in data.tf. A change does not replace a live instance: that needs -replace."
  type        = string
  default     = null

  validation {
    condition     = var.next_cloud_image_id == null || can(regex("^ami-[0-9a-f]+$", var.next_cloud_image_id))
    error_message = "The image ID must be an AMI ID, such as ami-0123456789abcdef0, or null."
  }
}

variable "domain" {
  description = "Public domain for the Nextcloud instance. The A record in the dns root points it at the Elastic IP. It is the name AIO requests a Let's Encrypt cert for. Set in secret.auto.tfvars."
  type        = string
}

variable "next_cloud_backup_schedules" {
  description = "DLM snapshot schedules for the Nextcloud instance. The daily cron runs 30 min after the pg_dumpall timer so the dump lands inside the same snapshot; weekly and monthly are staggered off it so schedules do not collide."
  type = list(object({
    name            = string
    cron_expression = string
    retain_count    = number
  }))
  default = [
    { name = "daily", cron_expression = "cron(30 4 * * ? *)", retain_count = 7 },
    { name = "weekly", cron_expression = "cron(30 5 ? * SUN *)", retain_count = 4 },
    { name = "monthly", cron_expression = "cron(30 6 1 * ? *)", retain_count = 6 },
  ]
}

variable "ssm_scratch_bucket_prefix" {
  description = "Name prefix for the aws_ssm scratch bucket. The account ID, region, and `-an` namespace suffix are appended (final name: <prefix>-<account-id>-<region>-an)."
  type        = string
  default     = "scottishwidow-ssm-scratch"
}

variable "ssm_scratch_expiration_days" {
  description = "Days after which scratch-bucket objects (and stalled multipart uploads) are expired. Contents are transient transfer artifacts."
  type        = number
  default     = 1

  validation {
    condition     = var.ssm_scratch_expiration_days >= 1
    error_message = "Lifecycle expiration must be at least 1 day."
  }
}
