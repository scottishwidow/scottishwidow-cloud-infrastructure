moved {
  from = module.identity_center.aws_ssoadmin_account_assignment.this["AdministratorAccess/development"]
  to   = module.identity_center.aws_ssoadmin_account_assignment.this["AdministratorAccess/workloads"]
}

moved {
  from = module.identity_center.aws_ssoadmin_account_assignment.this["ViewOnlyAccess/development"]
  to   = module.identity_center.aws_ssoadmin_account_assignment.this["ViewOnlyAccess/workloads"]
}
