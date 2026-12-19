resource "aws_organizations_organization" "this" {
  feature_set                   = var.feature_set
  aws_service_access_principals = var.aws_service_access_principals
  enabled_policy_types          = var.enabled_policy_types

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_organizations_account" "this" {
  for_each = var.accounts

  name      = each.value.name
  email     = each.value.email
  parent_id = coalesce(each.value.parent_id, aws_organizations_organization.this.roots[0].id)
  tags      = each.value.tags

  close_on_deletion = false

  lifecycle {
    prevent_destroy = true
    # AWS does not return these attributes, so an imported account has no value for them.
    # A change to either attribute forces a new account.
    ignore_changes = [role_name, iam_user_access_to_billing]
  }
}
