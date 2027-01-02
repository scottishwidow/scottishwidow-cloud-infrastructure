terraform {
  backend "s3" {
    bucket       = "tf-state-scottishwidow-workloads"
    key          = "aws/workloads/honeynet/corpus/terraform.tfstate"
    region       = "eu-central-1"
    encrypt      = true
    use_lockfile = true
  }
}
