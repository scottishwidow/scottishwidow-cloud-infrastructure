module "bootstrap" {
  source         = "../../../modules/bootstrap"
  aws_account_id = var.aws_account_id
  env            = "hetzner"
  tags           = { env = "hetzner", management = "bootstrap" }
}
