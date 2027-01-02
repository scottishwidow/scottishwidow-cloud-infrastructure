module "sensor_roles_anywhere" {
  source = "../../../../../modules/iam_roles_anywhere"

  name                     = var.sensor_writer_name
  ca_certificate_pem       = file(pathexpand(var.sensor_ca_certificate_path))
  role_arns                = [module.sensor_writer_role.arn]
  profile_enabled          = var.sensor_writer_profile_enabled
  session_duration_seconds = var.sensor_writer_session_duration_seconds

  tags = var.tags
}

module "sensor_writer_role" {
  source  = "terraform-aws-modules/iam/aws//modules/iam-role"
  version = "6.11.3"

  name            = var.sensor_writer_name
  use_name_prefix = false

  trust_policy_permissions = {
    RolesAnywhereFromSensorTrustAnchor = {
      actions = [
        "sts:AssumeRole",
        "sts:TagSession",
        "sts:SetSourceIdentity",
      ]
      principals = [{
        type        = "Service"
        identifiers = ["rolesanywhere.amazonaws.com"]
      }]
      condition = [
        {
          test     = "ArnEquals"
          variable = "aws:SourceArn"
          values   = [module.sensor_roles_anywhere.trust_anchor_arn]
        },
        {
          test     = "StringEquals"
          variable = "aws:PrincipalTag/x509Subject/CN"
          values   = [var.sensor_certificate_common_name]
        },
      ]
    }
  }

  create_inline_policy = true
  inline_policy_permissions = {
    # Roles Anywhere omits aws:SourceIp when it assumes the role, so the address limit cannot live in the trust policy.
    DenyOutsideSensorAddress = {
      effect    = "Deny"
      actions   = ["s3:*"]
      resources = ["*"]
      condition = [{
        test     = "NotIpAddress"
        variable = "aws:SourceIp"
        values   = ["${data.hcloud_primary_ip.sensor.ip_address}/32"]
      }]
    }
    CorpusWriteOnly = {
      actions = [
        "s3:PutObject",
        "s3:AbortMultipartUpload",
      ]
      resources = ["${local.corpus_bucket_arn}/*"]
    }
  }

  tags = var.tags
}
