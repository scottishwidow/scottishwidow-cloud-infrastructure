locals {
  honeypot_labels = merge(var.labels, { role = "honeypot" })

  honeypot_private_ips = {
    for index in range(var.honeypot_count) :
    "honeypot-${index + 1}" => cidrhost(data.hcloud_network.honeynet.ip_range, var.honeypot_1_host_number + index)
  }

  honeypot_user_data = templatefile("${path.module}/cloud-init.yaml.tftpl", {
    admin_ssh_public_key = data.hcloud_ssh_key.honeynet.public_key
    sensor_private_ip    = var.sensor_private_ip
    network_ip_range     = data.hcloud_network.honeynet.ip_range
    network_gateway_ip   = cidrhost(data.hcloud_network.honeynet.ip_range, 1)
  })
}
