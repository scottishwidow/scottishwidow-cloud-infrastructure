# Corpus

The `corpus` root owns the Corpus, the S3 bucket that keeps Honeynet telemetry. It also owns the Address Registry bucket, because that bucket must outlive the Honeynet too. For the environment, see the [Honeynet README](../../../../hetzner/honeynet/README.md). For the terms, see [CONTEXT.md](../../../../hetzner/honeynet/CONTEXT.md).

| Item | Value |
| --- | --- |
| Stack component | `aws/workloads/honeynet/corpus` |
| Stack | `aws-workloads` |
| State key | `aws/workloads/honeynet/corpus/terraform.tfstate` in `tf-state-scottishwidow-workloads` |
| Providers | `aws` |

## Resources

| Module | Owns |
| --- | --- |
| `corpus` | The Corpus bucket `<corpus_bucket_prefix>-<account-id>-<region>-an`. It is versioned, encrypted with SSE-S3, blocks public access and denies insecure transport. |
| `address_registry` | The Address Registry bucket `<address_registry_bucket_prefix>-<account-id>-<region>-an`. It has the same protections as the Corpus bucket. Each Registry Release is one Parquet file under its month prefix. |

The lifecycle rule uses these variables of `variables.tf`:

- It expires an object after `corpus_retention_days`.
- It expires a non-current version after `corpus_noncurrent_version_retention_days`.
- It aborts an incomplete multipart upload after `corpus_abort_incomplete_multipart_upload_days`.

The Address Registry lifecycle rule does not expire current objects, because DB-IP removes a Registry Release after about 60 days. It expires a non-current version after `address_registry_noncurrent_version_retention_days`, and aborts an incomplete multipart upload after `corpus_abort_incomplete_multipart_upload_days`.

## Access

The [`sensor_writer` root](../sensor_writer/README.md) owns the credential path that lets the Sensor write to the Corpus. The Hunt Host reads the Corpus and the Address Registry through its own instance profile. That access is in the [`hunt` root](../hunt/README.md). The Operator uploads each Registry Release with the `refresh-address-registry` workflow. See [Address Registry refresh](../../../../hetzner/honeynet/README.md#address-registry-refresh).

This root reads no Hetzner resource and no file outside its directory. You can plan, apply or destroy it when no Honeynet exists.

## Outputs

| Output | Use |
| --- | --- |
| `corpus_bucket_name`, `corpus_bucket_arn`, `corpus_bucket_regional_domain_name` | The Corpus bucket |
| `address_registry_bucket_name` | The `refresh-address-registry` workflow exports it as `ADDRESS_REGISTRY_BUCKET` |
| `address_registry_bucket_arn` | Reference only |

## Operation

From the repository root, plan this root alone:

```sh
atmos terraform plan aws/workloads/honeynet/corpus -s aws-workloads
```

The `apply` workflow applies this root in each provisioning, before `sensor_writer`.

## Rules

- The `destroy` workflow never destroys this root. The Corpus outlives the Honeynet.
- Only the `destroy-corpus` workflow destroys this root, with the Address Registry. Empty both buckets first, including all versions and delete markers. See [Full teardown](../../../../hetzner/honeynet/README.md#full-teardown).
- `corpus_bucket_prefix` and `address_registry_bucket_prefix` must match the same variables in the `hunt` root. `corpus_bucket_prefix` must also match the same variable in the `sensor_writer` root.
- The Corpus keeps source records verbatim. Normalise them in the Hunt views, not before the write.

## Decisions

- [ADR-0039](../../../../../docs/adr/0039-the-corpus-is-in-the-workloads-account.md): the Corpus is in the Workloads account
- [ADR-0020](../../../../../docs/adr/0020-the-corpus-keeps-source-records-verbatim.md): the Corpus keeps source records verbatim
- [ADR-0022](../../../../../docs/adr/0022-the-corpus-outlives-the-honeynet.md): the Corpus outlives the Honeynet
- [ADR-0024](../../../../../docs/adr/0024-the-address-registry-lives-outside-the-corpus.md): the Address Registry lives outside the Corpus
- [ADR-0027](../../../../../docs/adr/0027-the-sensor-writer-is-disposable-and-the-corpus-root-stands-alone.md): the `corpus` root stands alone
