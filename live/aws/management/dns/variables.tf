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

variable "domain_name" {
  description = "Registered domain and name of the hosted zone. Set in secret.auto.tfvars."
  type        = string
}

variable "hosted_zone_comment" {
  description = "Comment of the hosted zone. The default is the comment that the Route 53 Registrar set. Keep it, or Terraform changes the comment of the hosted zone."
  type        = string
  default     = "HostedZone created by Route53 Registrar"
}

variable "record_ttl" {
  description = "TTL in seconds of each record in the hosted zone"
  type        = number
  default     = 300
}

variable "next_cloud_instance_name" {
  description = "Name tag of the Elastic IP of the Nextcloud instance"
  type        = string
  default     = "nextcloud"
}

variable "next_cloud_domain" {
  description = "Public domain of the Nextcloud instance. The A record points it at the Elastic IP. Set in secret.auto.tfvars."
  type        = string
}

variable "home_next_cloud_domain" {
  description = "Domain of the home Nextcloud. The home Nextcloud is not the Nextcloud instance. Set in secret.auto.tfvars."
  type        = string
}

variable "home_next_cloud_address" {
  description = "IPv4 address that the home Nextcloud A record points at. Set in secret.auto.tfvars."
  type        = string
}

variable "google_site_verification" {
  description = "Full name and target of the CNAME record with which Google verifies the domain. Set in secret.auto.tfvars."
  type = object({
    name   = string
    target = string
  })
}

variable "home_next_cloud_certbot_user_name" {
  description = "Name of the IAM user that Certbot on the home Nextcloud uses to answer Let's Encrypt DNS-01 challenges"
  type        = string
  default     = "nextcloud-certbot"
}
