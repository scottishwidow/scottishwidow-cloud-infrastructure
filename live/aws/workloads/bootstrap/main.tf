module "bootstrap" {
  source         = "../../../../modules/bootstrap"
  aws_account_id = var.aws_account_id
  env            = "workloads"
  tags           = { env = "workloads", management = "bootstrap" }
}
