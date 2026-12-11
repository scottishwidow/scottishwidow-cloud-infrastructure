# Management

The `management` AWS environment. It hosts one self-managed EC2 instance — the
**Nextcloud instance** — and contains the Terraform that provisions it and the
standalone Ansible that configures it. For the roots and the procedures, see
[README.md](./README.md).

## Language

**Nextcloud instance**:
The single EC2 host (Graviton/arm64, `t4g.small`) that runs Nextcloud. Tagged
`Name=nextcloud`, reachable only via SSM.
_Avoid_: server, box, VM (in docs/code).

**Nextcloud AIO**:
Nextcloud's All-in-One distribution. Not one container — a stack (Apache,
Nextcloud/PHP-FPM, PostgreSQL, Redis) orchestrated by a single **mastercontainer**.
_Avoid_: "Nextcloud" alone when you mean the whole AIO stack.

**Mastercontainer**:
The `nextcloud/all-in-one` container that manages the rest of the AIO stack via
the Docker socket and serves the AIO admin interface on port 8080.

**Control node**:
The machine that runs Ansible — here, the operator's local workstation. Not the
Nextcloud instance.
_Avoid_: controller, runner.

**Scratch bucket**:
The S3 bucket the `amazon.aws.aws_ssm` connection plugin uses as a file-transfer
side-channel (module `.py` files move through it via presigned URLs). Transient
contents; lifecycle-expired.
_Avoid_: state bucket (that is the separate Terraform backend bucket).

**SSM connection**:
The `amazon.aws.aws_ssm` Ansible connection plugin. The only transport to the
instance — no SSH, no inbound 22. See ADR-0001.

**Public address**:
An Elastic IP (the ec2-instance module's `create_eip`) gives the instance a stable
address that survives the instance replacement triggered by `user_data` edits. The data plane
is world-facing: the security group opens 80/443 to `0.0.0.0/0` so AIO can serve
clients and complete Let's Encrypt HTTP-01 validation. The control plane stays
SSM-only.
_Avoid_: confusing this with the auto-assigned public IP (not durable).

**Backup policy**:
The DLM policy that takes nightly EBS snapshots of the Nextcloud instance. All
Nextcloud state is on the one root volume, so one snapshot holds the database and the
files at the same instant. The snapshot is the restore path. See ADR-0003.
_Avoid_: "backup" alone when you mean the Escape-hatch dump.

**Escape-hatch dump**:
The nightly `pg_dumpall` that the `nextcloud_pg_dump` role writes to the root disk.
It is not a restore path. Use it only for a corrupt Postgres cluster that does not
replay its WAL. See the [`nextcloud_pg_dump` role](./nextcloud/ansible/roles/nextcloud_pg_dump/README.md).
_Avoid_: "the backup", or treating it as equal to the snapshot.
