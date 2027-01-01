# Context Map

## Contexts

- [Management](./live/aws/management/CONTEXT.md): the Nextcloud instance and its configuration.
- [Organization](./live/aws/organization/README.md): the AWS Organization, its Member accounts and the IAM Identity Center access. Its terms are in [Shared language](#shared-language).
- [Honeynet](./live/hetzner/honeynet/CONTEXT.md): the Honeypots, the Sensor, the Corpus and the Hunt Host. The Hetzner roots are in `live/hetzner/honeynet/` and the AWS roots are in `live/aws/honeynet/`. Its one `CONTEXT.md` covers both directories. There is no `honeynet` AWS account.

## Relationships

- **Honeynet and the other contexts**: the Honeynet shares no network, Hetzner project, Hetzner token or SSH key with another context. No other context may route to it or trust it.
- **Honeynet to the Management account**: the Corpus and the Hetzner state bucket are in the Management account. See [ADR-0018](./docs/adr/0018-the-corpus-is-an-s3-bucket-in-the-shared-aws-account.md). The Sensor can only write to the Corpus, and it holds no long-lived credential. See [ADR-0019](./docs/adr/0019-the-sensor-holds-no-long-lived-aws-credential.md).
- **Hunt Host and Nextcloud**: they share no network, because the Hunt Host parses content that an attacker controls.
- **Organization to every AWS context**: the other AWS roots run in the Management account, which owns the organization. A service control policy or a resource control policy never applies to the Management account. See [ADR-0031](./docs/adr/0031-the-estate-is-an-aws-organization-and-workloads-leave-the-management-account.md).

## Shared language

These terms apply to every context.

**Management account**:
The AWS account that owns the AWS Organization. It holds the organization and the Terraform state buckets. Workloads do not belong in it. It is not the `management` environment, which is the Nextcloud environment.
*Avoid*: Shared account, master account, payer account, main account

**Member account**:
An AWS account in the organization that is not the Management account.
*Avoid*: Child account, sub-account, linked account

**Development account**:
The Member account for the workloads of every environment.
*Avoid*: Dev account, workload account, sandbox

**Durable root**:
A root that outlives a Teardown of its environment. No destroy workflow contains it.
*Avoid*: Persistent root, permanent root, protected root

**Teardown**:
The destruction of every root of one environment that is not a Durable root.
*Avoid*: Decommission, cleanup

**Breaking change**:
A change that makes the operator of an existing environment do a manual step beyond a normal apply or playbook run. A moved root or a replaced operator command is a Breaking change. The first apply of a new root and the replacement of a disposable host are not.
*Avoid*: Major change, incompatible change
