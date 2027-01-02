output "sensor_public_ipv4" {
  value = data.hcloud_primary_ip.sensor.ip_address
}

output "sensor_private_ip" {
  value = module.sensor.private_ip
}

output "ansible_inventory" {
  value = {
    sensors = {
      hosts = {
        sensor = {
          ansible_host = data.hcloud_primary_ip.sensor.ip_address
          ansible_port = var.admin_ssh_port
        }
      }
      vars = {
        ssh_hardening_allow_tcp_forwarding = "local"
        honeynet_network_ip_range          = data.hcloud_network.honeynet.ip_range
        honeypot_forwarding                = local.honeypot_forwarding
        honeypot_port_redirects            = var.honeypot_port_redirects
        sensor_private_ip                  = module.sensor.private_ip
        proxy_port                         = var.proxy_port
        collector_port                     = var.collector_port
        sinkhole_redirects                 = local.sinkhole_redirects
        sinkhole_ftp_data_port             = var.sinkhole_ports.ftp_data
        log_volume_device                  = module.sensor_log_volume.linux_device
      }
    }
  }
}
