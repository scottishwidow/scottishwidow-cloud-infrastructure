output "floating_ip_id" {
  value = hcloud_floating_ip.this.id
}

output "ip_address" {
  value = hcloud_floating_ip.this.ip_address
}
