# Sensor writer

The `sensor_writer` root owns the credential path that lets the Sensor write to the Corpus. It is disposable: the `apply` workflow creates it and the `destroy` workflow destroys it with the Honeynet. For the environment, see the [Honeynet README](../../../../hetzner/honeynet/README.md). For the terms, see [CONTEXT.md](../../../../hetzner/honeynet/CONTEXT.md).

| Item | Value |
| --- | --- |
| Stack component | `aws/workloads/honeynet/sensor_writer` |
| Stack | `aws-workloads` |
| State key | `aws/workloads/honeynet/sensor_writer/terraform.tfstate` in `tf-state-scottishwidow-workloads` |
| Providers | `aws`, `hcloud` |

## Resources

| Module | Owns |
| --- | --- |
| `sensor_roles_anywhere` | The IAM Roles Anywhere trust anchor for the Sensor CA, and the profile that issues Sensor sessions |
| `sensor_writer_role` | The write-only IAM role that the Sensor assumes |

## Sensor access

- The trust policy accepts only a session from the Sensor trust anchor, for a certificate with the common name `sensor_certificate_common_name`.
- The permission policy allows only `s3:PutObject` and `s3:AbortMultipartUpload` on the Corpus objects. The Sensor cannot read, list or delete.
- The permission policy denies every S3 action from an address other than the Sensor primary IPv4. Roles Anywhere does not send `aws:SourceIp` to the trust policy, so this limit is in the permission policy.
- One session lives for `sensor_writer_session_duration_seconds` seconds.

## Inputs read at plan

| Input | Source | Requirement |
| --- | --- | --- |
| Sensor CA certificate | `sensor_ca_certificate_path`, default `live/hetzner/honeynet/pki/ca.crt` | The `apply` workflow generates it. It must exist. |
| Sensor primary IPv4 | Hetzner primary IP named `sensor_ipv4_name`, default `sensor-ipv4` | The `bootstrap` root creates it. `HONEYNET_HCLOUD_TOKEN` must be set. |
| Corpus bucket name | Built from `corpus_bucket_prefix`, the account ID and the region | The [`corpus` root](../corpus/README.md) creates the bucket. |

Thus `bootstrap` and `pki/` must exist before you plan or apply this root.

## Outputs

| Output | Use |
| --- | --- |
| `sensor_trust_anchor_arn`, `sensor_profile_arn`, `sensor_writer_role_arn` | The Sensor credential path |
| `ansible_inventory` | The `configure` workflow writes it to the Honeynet inventory as `corpus.json`. The `vector` and `corpus_credential` roles and `verify.yml` read it. |

## Operation

From the repository root, plan this root alone:

```sh
atmos terraform plan aws/workloads/honeynet/sensor_writer -s aws-workloads
```

The `apply` workflow applies this root after `corpus`. The `destroy` workflow destroys it after `sensor` and before `bootstrap`.

To revoke every Sensor certificate, set `sensor_writer_profile_enabled = false` and apply. There is no CRL.

## Rules

- `corpus_bucket_prefix` must match the same variable in the `corpus` root.
- Destroy this root before `bootstrap` and before the `destroy` workflow deletes `pki/`. The `destroy` workflow keeps this order.

## Decisions

- [ADR-0019](../../../../../docs/adr/0019-the-sensor-holds-no-long-lived-aws-credential.md): the Sensor holds no long-lived AWS credential
- [ADR-0023](../../../../../docs/adr/0023-the-bootstrap-root-is-disposable-and-the-sensor-address-is-read-at-apply.md): the Sensor address is read at apply
- [ADR-0027](../../../../../docs/adr/0027-the-sensor-writer-is-disposable-and-the-corpus-root-stands-alone.md): the Sensor writer is disposable
