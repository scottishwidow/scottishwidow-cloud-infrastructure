output "hosted_zone_id" {
  description = "ID of the public hosted zone."
  value       = module.zone.id
}

output "name_servers" {
  description = "Name servers of the hosted zone. They must match the name servers of the domain registration."
  value       = module.zone.name_servers
}

output "home_next_cloud_certbot_user_name" {
  description = "IAM user for Certbot on the home Nextcloud. Create its access key out of band: aws iam create-access-key --user-name <name>."
  value       = module.home_next_cloud_certbot.name
}
