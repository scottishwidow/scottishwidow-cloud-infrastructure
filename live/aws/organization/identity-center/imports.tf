data "aws_ssoadmin_permission_set" "imported" {
  for_each = local.permission_sets

  instance_arn = local.instance_arn
  name         = each.key
}

import {
  for_each = local.permission_sets

  to = module.identity_center.aws_ssoadmin_permission_set.this[each.key]
  id = "${data.aws_ssoadmin_permission_set.imported[each.key].arn},${local.instance_arn}"
}

import {
  for_each = { for name, permission_set in local.permission_sets : name => one(permission_set.managed_policy_arns) }

  to = module.identity_center.aws_ssoadmin_managed_policy_attachment.this["${each.key}/${each.value}"]
  id = "${each.value},${data.aws_ssoadmin_permission_set.imported[each.key].arn},${local.instance_arn}"
}

import {
  for_each = local.permission_sets

  to = module.identity_center.aws_ssoadmin_account_assignment.this["${each.key}/management"]
  id = join(",", [
    data.aws_identitystore_group.administrators.group_id,
    "GROUP",
    var.management_account_id,
    "AWS_ACCOUNT",
    data.aws_ssoadmin_permission_set.imported[each.key].arn,
    local.instance_arn,
  ])
}
