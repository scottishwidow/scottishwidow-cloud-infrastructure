terraform {
  backend "s3" {
    bucket       = "tf-state-scottishwidow-workloads"
    key          = "aws/workloads/honeynet/hunt/terraform.tfstate"
    region       = "eu-central-1"
    encrypt      = true
    use_lockfile = true
  }
}
