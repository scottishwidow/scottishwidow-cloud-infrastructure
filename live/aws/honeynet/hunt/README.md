# Hunt

The `hunt` root owns the Hunt Host, a `t4g.medium` EC2 instance that runs DuckDB queries against the Corpus. The Hunt Host is disposable. It parses content that an attacker controls, so it has its own VPC and accepts no inbound connections. For the environment, see the [Honeynet README](../../../hetzner/honeynet/README.md). For the terms, see [CONTEXT.md](../../../hetzner/honeynet/CONTEXT.md).

| Item | Value |
| --- | --- |
| Stack component | `aws/honeynet/hunt` |
| Stack | `honeynet` |
| State key | `honeynet/hunt/terraform.tfstate` in `tf-state-scottishwidow-hetzner` |
| Providers | `aws` |

## Resources

| Module | Owns |
| --- | --- |
| `vpc` | The hunt VPC `10.40.0.0/26` with four subnets in `eu-central-1a`. The Hunt Host uses `public_1`. |
| `hunt_host` | The Hunt Host: Ubuntu 24.04 minimal arm64, a 20 GB encrypted gp3 root volume, a public IPv4 |
| `hunt_host_sg` | The security group: no inbound rules, HTTPS outbound only |
| `hunt_host_role` | The instance role: SSM Session Manager, and `s3:ListBucket` and `s3:GetObject` on the Corpus |
| `ssm_scratch` | The scratch bucket for the `aws_ssm` Ansible connection. Objects expire after 1 day. |

This root does not read the `corpus` state. It builds the Corpus bucket name from `corpus_bucket_prefix`, the account ID and the region.

## Outputs

| Output | Use |
| --- | --- |
| `hunt_host_instance_id` | The target of an SSM session |
| `ssm_scratch_bucket_name` | The `configure-hunt` and `verify-hunt` workflows export it as `SSM_SCRATCH_BUCKET` |
| `corpus_bucket_name` | The workflows export it as `CORPUS_BUCKET` |
| `hunt_vpc_id`, `hunt_host_role_arn`, `ssm_scratch_bucket_region` | Reference only |

## Ansible

Ansible configures the Hunt Host over SSM only. The inventory finds the instance by the tags `Name=hunt-host` and `env=honeynet`.

| Playbook | Does |
| --- | --- |
| `site.yml` | Runs the `duckdb` and `corpus_views` roles |
| `verify.yml` | Checks that the views open, that a `dt` filter reads one partition only, that the Session Evidence probe joins to its Suricata flow, that every closed Cowrie session has a duration, that `corpus_coverage` has rows for each source, and that a 13-month scan completes. It also checks that the Operator profile reads the Corpus from the workstation. |

| Role | Does |
| --- | --- |
| `duckdb` | Installs the DuckDB CLI and the `httpfs` and `aws` extensions with pinned checksums, writes the session file and installs the `hunt` command |
| `corpus_views` | Creates the normalising views in `/var/lib/hunt/hunt.duckdb` |

The database holds views only. Every query reads the Corpus over S3, so a rewritten view runs again over all stored records with no reprocessing.

| View | Holds |
| --- | --- |
| `corpus_records` | Every Corpus record, verbatim |
| `suricata_records`, `suricata_events`, `suricata_alerts`, `suricata_flows` | Suricata EVE records |
| `cowrie_records`, `cowrie_events` | Cowrie records |
| `opencanary_records`, `opencanary_events` | OpenCanary records |
| `honeypot_sessions` | Honeypot sessions from Cowrie and OpenCanary |
| `flow_sessions` | Suricata flows joined to Honeypot sessions |
| `corpus_coverage` | One row for each `source`, `host` and `dt`, with the first and last event time and the record count |

## Provisioning

The `apply` workflow applies this root last. To provision the Hunt Host alone:

```sh
atmos workflow apply-hunt -f honeynet      # applies this root
atmos workflow configure-hunt -f honeynet  # installs DuckDB and creates the views
atmos workflow verify-hunt -f honeynet     # runs verify.yml
```

Run the Honeynet `verify` workflow before `verify-hunt`. `verify-hunt` looks for the Session Evidence probe from the last 7 days.

## Run a Hunt

Open an SSM session from the repository root, then run `hunt`:

```sh
atmos terraform init aws/honeynet/hunt -s honeynet
aws ssm start-session --target "$(atmos terraform output aws/honeynet/hunt -s honeynet --skip-init -- -raw hunt_host_instance_id)"
hunt
```

`hunt` opens the database read-only, loads the Corpus secret from the instance profile and sets a spill directory for the session. DuckDB has a memory limit of 2 GB.

Filter on `dt` so that a query reads only the partitions it needs. To compare counts across periods, divide by the collection time in `corpus_coverage`.

## Teardown

```sh
atmos terraform destroy aws/honeynet/hunt -s honeynet
```

The Corpus does not change. The `destroy` workflow also destroys this root first.

## Rules

- The only transport to the Hunt Host is SSM. There is no SSH key and no inbound port.
- `corpus_bucket_prefix` must match the same variable in the `corpus` root.
- `hunt_host_instance_type` must be arm64, to match the AMI.
- The `tags` must not match the management VPC data source in the Nextcloud root.
- Do not store Corpus data in the hunt database. Change a view in `roles/corpus_views/templates/views.sql.j2`, then run `configure-hunt`.

## Decisions

- [ADR-0018](../../../../docs/adr/0018-the-corpus-is-an-s3-bucket-in-the-shared-aws-account.md): the Corpus is an S3 bucket in the shared AWS account
- [ADR-0020](../../../../docs/adr/0020-the-corpus-keeps-source-records-verbatim.md): the Corpus keeps source records verbatim
- [ADR-0022](../../../../docs/adr/0022-the-corpus-outlives-the-honeynet.md): the Corpus outlives the Honeynet, and `corpus_coverage`
