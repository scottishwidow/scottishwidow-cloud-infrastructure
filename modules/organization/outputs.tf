output "organization_id" {
  description = "ID of the organization"
  value       = aws_organizations_organization.this.id
}

output "organization_arn" {
  description = "ARN of the organization"
  value       = aws_organizations_organization.this.arn
}

output "management_account_id" {
  description = "ID of the management account"
  value       = aws_organizations_organization.this.master_account_id
}

output "root_id" {
  description = "ID of the organization root"
  value       = aws_organizations_organization.this.roots[0].id
}

output "account_ids" {
  description = "IDs of the member accounts, keyed like `var.accounts`"
  value       = { for key, account in aws_organizations_account.this : key => account.id }
}
