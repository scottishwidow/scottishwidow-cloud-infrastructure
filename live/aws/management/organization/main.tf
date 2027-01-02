module "organization" {
  source = "../../../../modules/organization"

  aws_service_access_principals = ["account.amazonaws.com", "sso.amazonaws.com"]
  enabled_policy_types          = ["RESOURCE_CONTROL_POLICY", "SERVICE_CONTROL_POLICY"]

  accounts = {
    workloads = {
      email = var.workloads_account_email
      tags  = { management = "terraform" }
    }
  }
}
