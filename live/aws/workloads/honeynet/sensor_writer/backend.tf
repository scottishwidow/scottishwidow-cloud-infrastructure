terraform {
  backend "s3" {
    bucket       = "tf-state-scottishwidow-workloads"
    key          = "aws/workloads/honeynet/sensor_writer/terraform.tfstate"
    region       = "eu-central-1"
    encrypt      = true
    use_lockfile = true
  }
}
