module "organization" {
  source = "../../../modules/organization"

  feature_set                   = "ALL"
  aws_service_access_principals = ["sso.amazonaws.com"]
  enabled_policy_types          = ["RESOURCE_CONTROL_POLICY", "SERVICE_CONTROL_POLICY"]

  accounts = {
    development = {
      name  = "development"
      email = var.development_account_email
      tags  = { management = "terraform" }
    }
  }
}
