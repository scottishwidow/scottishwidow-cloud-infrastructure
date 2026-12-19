# Nextcloud instance — Ansible (over SSM)

Standalone Ansible that configures the Nextcloud instance in the `management`
environment. It reaches the host **only over AWS Systems Manager (SSM)** — there
is no SSH key and no inbound port 22. See
[ADR-0001](../../../../../docs/adr/0001-ansible-over-ssm.md) and [../../CONTEXT.md](../../CONTEXT.md).

```text
ansible/
├── ansible.cfg                          # config (auto-loaded from this dir)
├── requirements.yml                     # pinned collections
├── collections/                         # installed collections (not in Git)
├── inventory/
│   ├── management.aws_ec2.yml           # dynamic inventory (discovers by tag)
│   └── group_vars/nextcloud.yml         # aws_ssm connection wiring
├── roles/
│   ├── nextcloud_aio/                   # AIO mastercontainer (base stack)
│   ├── nextcloud_pg_dump/               # nightly escape-hatch pg_dumpall
│   └── system_swap/                     # swap file on the instance
└── playbooks/
    ├── ping.yml                         # SSM connectivity tracer
    └── nextcloud-aio.yml                # swap, AIO mastercontainer, pg_dump
```

`group_vars/` sits next to the inventory file so Ansible loads it for the
dynamically-discovered `nextcloud` group.

## Control-node prerequisites

The control node is the operator's workstation (not the instance). It needs:

- **AWS CLI v2** — <https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html>
- **Session Manager plugin** — the `aws_ssm` connection plugin shells out to it.
  <https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager-working-with-install-plugin.html>
  Verify with `session-manager-plugin --version`.
- **boto3 / botocore** — required by both the `aws_ec2` inventory plugin and the
  `aws_ssm` connection plugin. Install into the **same** Python environment that
  runs Ansible, e.g. `pip install boto3 botocore`.
- **Ansible collections** — install the pinned set. Run the command in this
  directory. `ansible.cfg` sets `collections_path` to `./collections`, so
  Ansible loads the pinned versions and not the collections of the `ansible`
  package:

  ```sh
  ansible-galaxy collection install -r requirements.yml
  ```

- **AWS credentials** with:
  - `ec2:DescribeInstances` (dynamic inventory discovery), and
  - `s3:PutObject` / `s3:GetObject` / `s3:DeleteObject` on the scratch bucket.

  The instance role needs **no** S3 permissions — only the control node's
  credentials touch the bucket (presigned URLs are generated here). See ADR-0001.

Provide credentials the usual way (`AWS_PROFILE`, env vars, or
`~/.aws/credentials`); the plugins read the ambient AWS configuration.

## Configure

Run the `configure` workflow from the repository root:

```sh
atmos workflow configure -f aws-management
```

The workflow exports `SSM_SCRATCH_BUCKET` and `AWS_REGION` from the `nextcloud`
outputs, installs the pinned collections, then runs `playbooks/nextcloud-aio.yml`.
The playbook runs these roles, in this order:

1. [`system_swap`](roles/system_swap/README.md): the swap file
2. [`nextcloud_aio`](roles/nextcloud_aio/README.md): the AIO mastercontainer
3. [`nextcloud_pg_dump`](roles/nextcloud_pg_dump/README.md): the Escape-hatch dump

A second run is idempotent.

## Run a playbook by hand

To run `ping.yml` or another playbook without the workflow, export the scratch
bucket first. Start in the repository root:

```sh
atmos terraform init aws/management/nextcloud -s aws-management
export SSM_SCRATCH_BUCKET="$(atmos terraform output aws/management/nextcloud -s aws-management --skip-init -- -raw ssm_scratch_bucket_name)"
export AWS_REGION="$(atmos terraform output aws/management/nextcloud -s aws-management --skip-init -- -raw ssm_scratch_bucket_region)"

cd live/aws/management/nextcloud/ansible

ansible-galaxy collection install -r requirements.yml
ansible-inventory --graph          # the inventory finds the instance by tag
ansible-playbook playbooks/ping.yml
```

A `pong` from `ping.yml` confirms the tag discovery, the SSM channel and the
module transfer through the scratch bucket.

## Verify the AIO mastercontainer

The admin interface is bound to localhost on the instance, so reach it with an
SSM **port-forward** — no public exposure, no SSH:

```sh
# Discover the instance by tag (same key the inventory uses):
INSTANCE_ID=$(aws ec2 describe-instances \
  --filters Name=tag:Name,Values=nextcloud Name=instance-state-name,Values=running \
  --query 'Reservations[].Instances[].InstanceId' --output text)

# Forward local 8080 -> instance 8080 over SSM (leave this running):
aws ssm start-session \
  --target "$INSTANCE_ID" \
  --document-name AWS-StartPortForwardingSession \
  --parameters '{"portNumber":["8080"],"localPortNumber":["8080"]}'
```

Then open <https://localhost:8080> in a browser. AIO serves the admin interface
over HTTPS with a self-signed certificate, so accept the browser warning; the
**AIO setup page** (showing the initial admin password) confirms the
mastercontainer is up.
