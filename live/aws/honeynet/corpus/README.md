# Corpus

The `corpus` root owns the Corpus, the S3 bucket that keeps Honeynet telemetry, and the credential path that lets the Sensor write to it. For the environment, see the [Honeynet README](../../../hetzner/honeynet/README.md). For the terms, see [CONTEXT.md](../../../hetzner/honeynet/CONTEXT.md).

| Item | Value |
| --- | --- |
| Stack component | `aws/honeynet/corpus` |
| Stack | `honeynet` |
| State key | `honeynet/corpus/terraform.tfstate` in `tf-state-scottishwidow-hetzner` |
| Providers | `aws`, `hcloud` |

## Resources

| Module | Owns |
| --- | --- |
| `corpus` | The Corpus bucket `<corpus_bucket_prefix>-<account-id>-<region>-an`. It is versioned, encrypted with SSE-S3, blocks public access and denies insecure transport. |
| `sensor_roles_anywhere` | The IAM Roles Anywhere trust anchor for the Sensor CA, and the profile that issues Sensor sessions |
| `sensor_writer_role` | The write-only IAM role that the Sensor assumes |

The lifecycle rule:

- Expires an object after `corpus_retention_days` (default 396 days, 13 months).
- Expires a non-current version after `corpus_noncurrent_version_retention_days` (default 30 days).
- Aborts an incomplete multipart upload after `corpus_abort_incomplete_multipart_upload_days` (default 7 days).

## Sensor access

- The trust policy accepts only a session from the Sensor trust anchor, for a certificate with the common name `sensor_certificate_common_name`.
- The permission policy allows only `s3:PutObject` and `s3:AbortMultipartUpload` on the Corpus objects. The Sensor cannot read, list or delete.
- The permission policy denies every S3 action from an address other than the Sensor primary IPv4. Roles Anywhere does not send `aws:SourceIp` to the trust policy, so this limit is in the permission policy.
- One session lives for `sensor_writer_session_duration_seconds` (default 3600).

The Hunt Host reads the Corpus through its own instance profile. That access is in the [`hunt` root](../hunt/README.md).

## Inputs read at plan

| Input | Source | Requirement |
| --- | --- | --- |
| Sensor CA certificate | `sensor_ca_certificate_path`, default `live/hetzner/honeynet/pki/ca.crt` | The `apply` workflow generates it. It must exist. |
| Sensor primary IPv4 | Hetzner primary IP named `sensor_ipv4_name`, default `sensor-ipv4` | The `bootstrap` root creates it. `HONEYNET_HCLOUD_TOKEN` must be set. |

Thus `bootstrap` and `pki/` must exist before you plan, apply or destroy this root.

## Outputs

| Output | Use |
| --- | --- |
| `corpus_bucket_name`, `corpus_bucket_arn`, `corpus_bucket_regional_domain_name` | The Corpus bucket |
| `sensor_trust_anchor_arn`, `sensor_profile_arn`, `sensor_writer_role_arn` | The Sensor credential path |
| `ansible_inventory` | The `configure` workflow writes it to the Honeynet inventory as `corpus.json`. The `vector` and `corpus_credential` roles and `verify.yml` read it. |

## Operation

Plan this root alone:

```sh
atmos terraform plan aws/honeynet/corpus -s honeynet
```

The `apply` workflow applies this root after `bootstrap` and the Sensor CA. A new Sensor address or a new CA after a Teardown changes the writer role and the trust anchor at the next `apply`.

To revoke every Sensor certificate, set `sensor_writer_profile_enabled = false` and apply. There is no CRL.

## Rules

- The `destroy` workflow never destroys this root. The Corpus outlives the Honeynet.
- Only the `destroy-corpus` workflow destroys this root. Empty the bucket first, including all versions and delete markers. See [Full teardown](../../../hetzner/honeynet/README.md#full-teardown).
- `corpus_bucket_prefix` must match the same variable in the `hunt` root.
- The Corpus keeps source records verbatim. Normalise them in the Hunt views, not before the write.

## Decisions

- [ADR-0018](../../../../docs/adr/0018-the-corpus-is-an-s3-bucket-in-the-shared-aws-account.md): the Corpus is an S3 bucket in the shared AWS account
- [ADR-0019](../../../../docs/adr/0019-the-sensor-holds-no-long-lived-aws-credential.md): the Sensor holds no long-lived AWS credential
- [ADR-0020](../../../../docs/adr/0020-the-corpus-keeps-source-records-verbatim.md): the Corpus keeps source records verbatim
- [ADR-0022](../../../../docs/adr/0022-the-corpus-outlives-the-honeynet.md): the Corpus outlives the Honeynet
- [ADR-0023](../../../../docs/adr/0023-the-bootstrap-root-is-disposable-and-the-sensor-address-is-read-at-apply.md): the Sensor address is read at apply
- [ADR-0024](../../../../docs/adr/0024-the-address-registry-lives-outside-the-corpus.md): the Address Registry lives outside the Corpus
