output "organization_id" {
  description = "ID of the organization"
  value       = module.organization.organization_id
}

output "management_account_id" {
  description = "ID of the management account"
  value       = module.organization.management_account_id
}

output "root_id" {
  description = "ID of the organization root"
  value       = module.organization.root_id
}

output "account_ids" {
  description = "IDs of the member accounts"
  value       = module.organization.account_ids
}
