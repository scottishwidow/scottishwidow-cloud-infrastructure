resource "hcloud_ssh_key" "honeynet" {
  name       = var.ssh_key_name
  public_key = file(pathexpand(var.ssh_public_key_path))
  labels     = { env = "honeynet", management = "bootstrap" }
}

resource "hcloud_primary_ip" "sensor" {
  name              = var.sensor_ipv4_name
  type              = "ipv4"
  location          = var.location
  auto_delete       = false
  delete_protection = true
  labels            = { env = "honeynet", management = "bootstrap", role = "sensor" }
}

module "honeypot_address" {
  source   = "../../../../modules/hcloud_floating_ip"
  for_each = local.floating_honeypot_names

  name              = "${each.key}-ipv4"
  location          = var.location
  delete_protection = true
  labels            = { env = "honeynet", management = "bootstrap", role = "honeypot-address" }
}
