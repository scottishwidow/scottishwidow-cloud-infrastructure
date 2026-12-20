output "permission_set_arns" {
  description = "ARNs of the permission sets, keyed by permission set name"
  value       = { for name, permission_set in aws_ssoadmin_permission_set.this : name => permission_set.arn }
}
