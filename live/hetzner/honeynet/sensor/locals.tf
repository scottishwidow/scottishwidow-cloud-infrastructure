locals {
  sensor_labels = merge(var.labels, { role = "sensor" })

  honeypot_private_ips = {
    for index in range(var.honeypot_count) :
    "honeypot-${index + 1}" => cidrhost(data.hcloud_network.honeynet.ip_range, var.honeypot_1_host_number + index)
  }
  floating_honeypot_addresses = { for name, floating_ip in data.hcloud_floating_ip.honeypot : name => floating_ip.ip_address }
  honeypot_addresses          = merge({ "honeypot-1" = data.hcloud_primary_ip.sensor.ip_address }, local.floating_honeypot_addresses)

  honeypot_forwarding = {
    for name, private_ip in local.honeypot_private_ips :
    name => { address = local.honeypot_addresses[name], private_ip = private_ip }
  }

  redirected_public_ports = [for public_port in keys(var.honeypot_port_redirects) : tonumber(public_port)]
  dnat_kept_ports         = setsubtract(var.honeypot_tcp_ports, local.redirected_public_ports)

  dnat_redirect_rules = flatten([
    for honeypot in values(local.honeypot_forwarding) : [
      for public_port, honeypot_port in var.honeypot_port_redirects :
      "ip saddr != $honeynet ip daddr ${honeypot.address} tcp dport ${public_port} dnat to ${honeypot.private_ip}:${honeypot_port}"
    ]
  ])
  dnat_kept_rules = length(local.dnat_kept_ports) == 0 ? [] : [
    for honeypot in values(local.honeypot_forwarding) :
    "ip saddr != $honeynet ip daddr ${honeypot.address} tcp dport { ${join(", ", local.dnat_kept_ports)} } dnat to ${honeypot.private_ip}"
  ]
  dnat_honeypot_rules = concat(local.dnat_redirect_rules, local.dnat_kept_rules)

  sinkhole_redirects = [
    { protocol = "tcp", port = 80, sinkhole_port = var.sinkhole_ports.http },
    { protocol = "tcp", port = 443, sinkhole_port = var.sinkhole_ports.https },
    { protocol = "udp", port = 53, sinkhole_port = var.sinkhole_ports.dns },
    { protocol = "tcp", port = 53, sinkhole_port = var.sinkhole_ports.dns },
    { protocol = "udp", port = 69, sinkhole_port = var.sinkhole_ports.tftp },
    { protocol = "tcp", port = 21, sinkhole_port = var.sinkhole_ports.ftp },
    { protocol = "tcp", port = var.sinkhole_ports.ftp_data, sinkhole_port = var.sinkhole_ports.ftp_data },
  ]
  dnat_sinkhole_rules = [
    for redirect in local.sinkhole_redirects :
    "ip saddr $honeynet ip daddr != $honeynet ${redirect.protocol} dport ${redirect.port} dnat to $sensor_private_ip:${redirect.sinkhole_port}"
  ]
  sinkhole_input_rules = [
    for redirect in local.sinkhole_redirects :
    "ip saddr $honeynet ${redirect.protocol} dport ${redirect.sinkhole_port} accept"
  ]

  dnat_rules = join("\n", concat(local.dnat_honeypot_rules, local.dnat_sinkhole_rules))

  sensor_user_data = templatefile("${path.module}/cloud-init.yaml.tftpl", {
    admin_ssh_public_key = data.hcloud_ssh_key.honeynet.public_key
    admin_ssh_port       = var.admin_ssh_port
    network_ip_range     = data.hcloud_network.honeynet.ip_range
    network_gateway_ip   = cidrhost(data.hcloud_network.honeynet.ip_range, 1)
    floating_addresses   = values(local.floating_honeypot_addresses)
    sensor_private_ip    = var.sensor_private_ip
    dnat_rules           = local.dnat_rules
    sinkhole_input_rules = join("\n", local.sinkhole_input_rules)
    proxy_port           = var.proxy_port
    collector_port       = var.collector_port
  })
}
