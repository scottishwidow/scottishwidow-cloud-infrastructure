data "hcloud_network" "honeynet" {
  name = var.network_name
}

data "hcloud_ssh_key" "honeynet" {
  name = var.ssh_key_name
}

data "hcloud_primary_ip" "sensor" {
  name = var.sensor_ipv4_name
}

data "hcloud_floating_ip" "honeypot" {
  for_each = toset([for name in keys(local.honeypot_private_ips) : name if name != "honeypot-1"])

  name = "${each.key}-ipv4"
}
