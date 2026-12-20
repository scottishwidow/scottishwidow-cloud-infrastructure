output "permission_set_arns" {
  description = "ARNs of the permission sets, keyed by permission set name"
  value       = module.identity_center.permission_set_arns
}
