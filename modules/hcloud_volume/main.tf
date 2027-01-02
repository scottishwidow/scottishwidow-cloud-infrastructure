resource "hcloud_volume" "this" {
  name              = var.name
  size              = var.size
  server_id         = var.server_id
  automount         = var.automount
  format            = var.format
  delete_protection = var.delete_protection
  labels            = var.labels
}

removed {
  from = hcloud_volume_attachment.this

  lifecycle {
    destroy = false
  }
}
