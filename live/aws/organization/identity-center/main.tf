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
