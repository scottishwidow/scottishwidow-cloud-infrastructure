module "bootstrap" {
  source         = "../../../../modules/bootstrap"
  aws_account_id = var.aws_account_id
  env            = "management"
  tags           = { env = "management", management = "bootstrap" }
}
