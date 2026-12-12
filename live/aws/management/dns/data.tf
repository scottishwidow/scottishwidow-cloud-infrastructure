data "aws_eip" "next_cloud" {
  filter {
    name   = "tag:Name"
    values = [var.next_cloud_instance_name]
  }
}
