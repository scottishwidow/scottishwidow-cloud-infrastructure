# Context Map

## Contexts

- [Nextcloud](./live/aws/management/CONTEXT.md) — the Nextcloud environment:
  the Nextcloud instance, its Terraform, and the Ansible that configures it. Its roots are in
  the Management account.
- [Organization](./live/aws/management/organization/README.md) — the Organization environment:
  the AWS Organization, its policy types, its trusted services, its Member accounts, and the
  IAM Identity Center access to each account.
  It has no `CONTEXT.md`. Its terms are in [Shared language](#shared-language).
- [Honeynet](./live/hetzner/honeynet/CONTEXT.md) — the `honeynet` environment: Honeypots
  that attract attacks for Suricata to inspect, and the Corpus and Hunt Host that hunt the
  telemetry they produce. The environment spans two directories: `live/hetzner/honeynet/`
  holds the Hetzner roots and the `CONTEXT.md`, and `live/aws/honeynet/` holds the AWS roots.
  `live/aws/honeynet/` is a logical environment inside the Management account. There is no
  `honeynet` AWS account. See [ADR-0018](./docs/adr/0018-the-corpus-is-an-s3-bucket-in-the-shared-aws-account.md)
  and [ADR-0031](./docs/adr/0031-the-estate-is-an-aws-organization-and-workloads-leave-the-management-account.md).

## Relationships

- **Honeynet → nothing inbound**: the Honeynet shares no network, Hetzner project,
  Hetzner token or SSH key with any other context. Nothing in another context may route to
  it or trust it.
- **Honeynet → Corpus (write only)**: the Sensor ships Suricata telemetry and Honeypot
  Session Evidence to the Corpus, an S3 bucket in the Management account. The Sensor can
  write and cannot read or delete, and it holds no long-lived credential — IAM Roles
  Anywhere issues short-lived ones, conditioned on the Sensor address.
  See [ADR-0019](./docs/adr/0019-the-sensor-holds-no-long-lived-aws-credential.md).
- **Hunt Host → Corpus (read only)**: the Hunt Host reads the Corpus through its instance
  profile. No reader credential exists. It has its own VPC and shares no network with
  Nextcloud, because it parses content an attacker controls.
- **Honeynet → Hetzner bootstrap (state only)**: the Honeynet keeps its state files
  under their own keys in the Hetzner state bucket, which `live/hetzner/bootstrap`
  creates. The bucket must exist first. The state bucket and the Corpus are the only
  shared resources, and both live in the Management account.
- **Organization → every AWS context (accounts)**: the AWS roots outside
  `live/aws/workloads/` run in the Management account, which owns the organization. The
  organization enables the service control policy and resource control policy types, and
  attaches no policy. A policy of either type can apply to a Member account, but never to
  the Management account.
  See [ADR-0031](./docs/adr/0031-the-estate-is-an-aws-organization-and-workloads-leave-the-management-account.md).
- **Scan → every context (code only)**: Trivy reads every `.tf` file in the repo,
  but it provisions nothing and holds no AWS credentials — it reads *code*, never
  live infrastructure. Its findings reach code scanning as alerts.

## Shared language

These terms apply to every context.

**Provider scope**:
The unit that isolates resources and credentials in one provider. It is an AWS account, a Hetzner project, an Azure subscription or a Google Cloud project.
*Avoid*: "Account" or "project" alone, for all providers

**Management account**:
The AWS account that owns the AWS Organization. Its Provider scope has the name `management`. It holds the organization, IAM Identity Center, the DNS zone and its own Terraform state bucket. Workloads do not belong in it.
*Avoid*: Shared account, master account, payer account, main account

**Member account**:
An AWS account in the organization that is not the Management account.
*Avoid*: Child account, sub-account, linked account

**Workloads account**:
The Member account for the workloads of every environment.
*Avoid*: Development account, dev account, workload account, sandbox

**Durable root**:
A root that outlives a Teardown of its environment. No destroy workflow contains it.
*Avoid*: Persistent root, permanent root, protected root

**Teardown**:
The destruction of every root of one environment that is not a Durable root.
*Avoid*: Decommission, cleanup

**Breaking change**:
A change that makes the operator of an existing environment do a manual step beyond a normal apply or playbook run. A moved root or a replaced operator command is a Breaking change. The first apply of a new root and the replacement of a disposable host are not.
*Avoid*: Major change, incompatible change
