locals {
  instance_arn      = one(data.aws_ssoadmin_instances.this.arns)
  identity_store_id = one(data.aws_ssoadmin_instances.this.identity_store_ids)

  accounts = merge({ management = var.management_account_id }, var.member_account_ids)

  permission_sets = {
    AdministratorAccess = {
      description         = "Administrator access."
      session_duration    = "PT8H"
      managed_policy_arns = ["arn:aws:iam::aws:policy/AdministratorAccess"]
      tags                = { management = "terraform" }
    }
    ViewOnlyAccess = {
      description         = "Permission set for RO access."
      session_duration    = "PT8H"
      managed_policy_arns = ["arn:aws:iam::aws:policy/job-function/ViewOnlyAccess"]
      tags                = { management = "terraform" }
    }
  }
}
