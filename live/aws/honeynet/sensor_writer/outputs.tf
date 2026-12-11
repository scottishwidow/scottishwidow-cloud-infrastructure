output "sensor_trust_anchor_arn" {
  description = "ARN of the Roles Anywhere trust anchor for the Sensor CA"
  value       = module.sensor_roles_anywhere.trust_anchor_arn
}

output "sensor_profile_arn" {
  description = "ARN of the Roles Anywhere profile that issues the Sensor sessions"
  value       = module.sensor_roles_anywhere.profile_arn
}

output "sensor_writer_role_arn" {
  description = "ARN of the write-only IAM role that the Sensor assumes"
  value       = module.sensor_writer_role.arn
}

output "ansible_inventory" {
  description = "Corpus values that the Sensor configuration and the verification run read"
  value = {
    sensors = {
      vars = {
        corpus_bucket_name             = local.corpus_bucket_name
        corpus_region                  = data.aws_region.current.region
        corpus_sensor_trust_anchor_arn = module.sensor_roles_anywhere.trust_anchor_arn
        corpus_sensor_profile_arn      = module.sensor_roles_anywhere.profile_arn
        corpus_sensor_role_arn         = module.sensor_writer_role.arn
        corpus_credential_common_name  = var.sensor_certificate_common_name
      }
    }
  }
}
