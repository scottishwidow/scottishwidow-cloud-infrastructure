resource "hcloud_floating_ip" "this" {
  name              = var.name
  type              = "ipv4"
  home_location     = var.location
  delete_protection = var.delete_protection
  labels            = var.labels
}
