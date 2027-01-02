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
  description = "Tags applied to all resources in this root"
  type        = map(string)
  default = {
    env        = "honeynet"
    management = "terraform"
    Name       = "sensor-writer"
  }
}

variable "corpus_bucket_prefix" {
  description = "Name prefix of the Corpus bucket. It must match the same variable in the `corpus` root, which creates the bucket."
  type        = string
  default     = "scottishwidow-honeynet-corpus"
}

variable "sensor_ipv4_name" {
  description = "Name of the Sensor primary IPv4 in Hetzner. The writer role permission policy denies every S3 action from another address. The `bootstrap` root creates the address under this name."
  type        = string
  default     = "sensor-ipv4"
}

variable "sensor_ca_certificate_path" {
  description = "Path to the PEM certificate of the Sensor CA. The CA is generated on the workstation at each provisioning, and the trust anchor takes this certificate as its bundle."
  type        = string
  default     = "../../../hetzner/honeynet/pki/ca.crt"
}

variable "sensor_certificate_common_name" {
  description = "Subject common name of the Sensor certificate. The writer role trust policy issues a session only to a certificate with this name, and Ansible issues the Sensor certificate with it."
  type        = string
  default     = "honeynet-sensor"
}

variable "sensor_writer_name" {
  description = "Name of the Roles Anywhere trust anchor, profile, and IAM role that let the Sensor write to the Corpus"
  type        = string
  default     = "honeynet-sensor-corpus-writer"
}

variable "sensor_writer_profile_enabled" {
  description = "Whether the Roles Anywhere profile issues sessions. Set to false to revoke every Sensor certificate, because there is no CRL."
  type        = bool
  default     = true
}

variable "sensor_writer_session_duration_seconds" {
  description = "Lifetime of the credentials that one Roles Anywhere session issues"
  type        = number
  default     = 3600

  validation {
    condition     = var.sensor_writer_session_duration_seconds >= 900 && var.sensor_writer_session_duration_seconds <= 43200
    error_message = "Session duration must be between 900 and 43200 seconds."
  }
}
