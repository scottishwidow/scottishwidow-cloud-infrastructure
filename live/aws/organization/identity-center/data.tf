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

data "aws_ssoadmin_permission_set" "imported" {
  for_each = local.permission_sets

  instance_arn = local.instance_arn
  name         = each.key
}
