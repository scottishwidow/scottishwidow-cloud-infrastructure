module "zone" {
  source  = "terraform-aws-modules/route53/aws"
  version = "6.5.1"

  name          = var.domain_name
  comment       = var.hosted_zone_comment
  force_destroy = false

  # Certbot owns the _acme-challenge TXT record. Do not declare it here.
  records = {
    next_cloud = {
      full_name = var.next_cloud_domain
      type      = "A"
      ttl       = var.record_ttl
      records   = [data.aws_eip.next_cloud.public_ip]
    }
    home_next_cloud = {
      full_name = var.home_next_cloud_domain
      type      = "A"
      ttl       = var.record_ttl
      records   = [var.home_next_cloud_address]
    }
    google_site_verification = {
      full_name = var.google_site_verification.name
      type      = "CNAME"
      ttl       = var.record_ttl
      records   = [var.google_site_verification.target]
    }
  }

  tags = var.tags
}

module "home_next_cloud_certbot" {
  source  = "terraform-aws-modules/iam/aws//modules/iam-user"
  version = "6.11.3"

  name = var.home_next_cloud_certbot_user_name

  create_login_profile = false
  create_access_key    = false

  create_inline_policy = true
  inline_policy_permissions = {
    # Certbot finds the hosted zone with ListHostedZones, which supports no resource-level permissions.
    FindHostedZone = {
      actions   = ["route53:ListHostedZones"]
      resources = ["*"]
    }
    WaitForChange = {
      actions   = ["route53:GetChange"]
      resources = ["arn:aws:route53:::change/*"]
    }
    ManageAcmeChallengeRecord = {
      actions   = ["route53:ChangeResourceRecordSets"]
      resources = [module.zone.arn]
      condition = [
        {
          test     = "ForAllValues:StringEquals"
          variable = "route53:ChangeResourceRecordSetsNormalizedRecordNames"
          values   = ["_acme-challenge.${lower(trimsuffix(var.home_next_cloud_domain, "."))}"]
        },
        {
          test     = "ForAllValues:StringEquals"
          variable = "route53:ChangeResourceRecordSetsRecordTypes"
          values   = ["TXT"]
        },
        {
          test     = "ForAllValues:StringEquals"
          variable = "route53:ChangeResourceRecordSetsActions"
          values   = ["UPSERT", "DELETE"]
        },
      ]
    }
  }

  tags = var.tags
}
