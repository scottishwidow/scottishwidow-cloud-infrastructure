data "aws_ssoadmin_instances" "this" {}

data "aws_identitystore_group" "administrators" {
  identity_store_id = local.identity_store_id

  alternate_identifier {
    unique_attribute {
      attribute_path  = "DisplayName"
      attribute_value = var.administrators_group_name
    }
  }
}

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

module "identity_center" {
  source = "../../../../modules/identity_center"

  instance_arn    = local.instance_arn
  permission_sets = local.permission_sets

  group_account_assignments = merge([
    for permission_set_name in keys(local.permission_sets) : {
      for account_name, account_id in local.accounts :
      "${permission_set_name}/${account_name}" => {
        group_id       = data.aws_identitystore_group.administrators.group_id
        permission_set = permission_set_name
        account_id     = account_id
      }
    }
  ]...)
}
