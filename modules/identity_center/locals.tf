locals {
  managed_policy_attachments = merge([
    for permission_set_name, permission_set in var.permission_sets : {
      for policy_arn in permission_set.managed_policy_arns :
      "${permission_set_name}/${policy_arn}" => {
        permission_set_name = permission_set_name
        policy_arn          = policy_arn
      }
    }
  ]...)
}
