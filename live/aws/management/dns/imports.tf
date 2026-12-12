import {
  to = module.zone.aws_route53_zone.this[0]
  id = var.hosted_zone_id
}

import {
  to = module.zone.aws_route53_record.this["next_cloud"]
  id = "${var.hosted_zone_id}_${trimsuffix(var.next_cloud_domain, ".")}_A"
}

import {
  to = module.zone.aws_route53_record.this["home_next_cloud"]
  id = "${var.hosted_zone_id}_${trimsuffix(var.home_next_cloud_domain, ".")}_A"
}

import {
  to = module.zone.aws_route53_record.this["google_site_verification"]
  id = "${var.hosted_zone_id}_${trimsuffix(var.google_site_verification.name, ".")}_CNAME"
}

import {
  to = module.home_next_cloud_certbot.aws_iam_user.this[0]
  id = var.home_next_cloud_certbot_user_name
}

import {
  to = module.home_next_cloud_certbot.aws_iam_user_policy.inline[0]
  id = "${var.home_next_cloud_certbot_user_name}:${var.home_next_cloud_certbot_user_name}"
}
