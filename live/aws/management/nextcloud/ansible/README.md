# Nextcloud Ansible

This directory holds the Ansible that configures the Nextcloud instance of the `management` environment. Ansible reaches the instance only through the SSM connection. There is no SSH key and no inbound port 22. See [ADR-0001](../../../../../docs/adr/0001-ansible-over-ssm.md). For the terms, see [CONTEXT.md](../../CONTEXT.md).

```text
ansible/
├── ansible.cfg                          # configuration, loaded from this directory
├── requirements.yml                     # pinned collections
├── collections/                         # installed collections, not in Git
├── inventory/
│   ├── management.aws_ec2.yml           # dynamic inventory, finds the instance by tag
│   └── group_vars/nextcloud.yml         # SSM connection settings
├── roles/
│   ├── nextcloud_aio/                   # AIO Mastercontainer
│   ├── nextcloud_pg_dump/               # Escape-hatch dump
│   └── system_swap/                     # swap file on the instance
└── playbooks/
    ├── ping.yml                         # SSM connection test
    └── nextcloud-aio.yml                # swap, AIO Mastercontainer, Escape-hatch dump
```

`group_vars/` is next to the inventory file, so Ansible loads it for the `nextcloud` group that the dynamic inventory finds.

## Control-node prerequisites

The control node is the workstation of the operator, not the instance. It needs:

- [AWS CLI v2](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html).
- The [Session Manager plugin](https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager-working-with-install-plugin.html). The SSM connection runs it. To verify, run `session-manager-plugin --version`.
- `boto3` and `botocore`, in the Python environment that runs Ansible. The `aws_ec2` inventory plugin and the SSM connection need them. Example: `pip install boto3 botocore`.
- The pinned Ansible collections. `ansible.cfg` sets `collections_path` to `./collections`, so Ansible loads the pinned versions and not the collections of the `ansible` package. Run the command in this directory:

  ```sh
  ansible-galaxy collection install -r requirements.yml
  ```

- AWS credentials with:
  - `ec2:DescribeInstances`, for the dynamic inventory.
  - `s3:PutObject`, `s3:GetObject` and `s3:DeleteObject` on the Scratch bucket.

  The instance role needs no S3 permission. The control node makes the presigned URLs, so only its credentials use the bucket. See ADR-0001.

The plugins read the usual AWS configuration: `AWS_PROFILE`, environment variables, or `~/.aws/credentials`.

## Playbooks

| Playbook | Does |
| --- | --- |
| `nextcloud-aio.yml` | Runs the roles below, in this order |
| `ping.yml` | Tests the tag discovery, the SSM connection and the file transfer through the Scratch bucket |

The roles of `nextcloud-aio.yml`:

1. [`system_swap`](roles/system_swap/README.md): the swap file
2. [`nextcloud_aio`](roles/nextcloud_aio/README.md): the AIO Mastercontainer
3. [`nextcloud_pg_dump`](roles/nextcloud_pg_dump/README.md): the Escape-hatch dump

A second run changes nothing.

## Configure

Run the `configure` workflow from the repository root:

```sh
atmos workflow configure -f aws-management
```

The workflow exports `SSM_SCRATCH_BUCKET` and `AWS_REGION` from the `nextcloud` outputs, installs the pinned collections, then runs `playbooks/nextcloud-aio.yml`.

## Run a playbook by hand

To run `ping.yml` or another playbook without the workflow, export the Scratch bucket first. Start in the repository root:

```sh
atmos terraform init aws/management/nextcloud -s aws-management
export SSM_SCRATCH_BUCKET="$(atmos terraform output aws/management/nextcloud -s aws-management --skip-init -- -raw ssm_scratch_bucket_name)"
export AWS_REGION="$(atmos terraform output aws/management/nextcloud -s aws-management --skip-init -- -raw ssm_scratch_bucket_region)"

cd live/aws/management/nextcloud/ansible

ansible-galaxy collection install -r requirements.yml
ansible-inventory --graph          # the inventory finds the instance by tag
ansible-playbook playbooks/ping.yml
```

A `pong` from `ping.yml` shows that the tag discovery, the SSM connection and the file transfer work.

## Verify the AIO mastercontainer

The admin interface binds to localhost on the instance. To reach it, forward a port over SSM. Start in any directory:

```sh
# Find the instance by the tag that the inventory uses:
INSTANCE_ID=$(aws ec2 describe-instances \
  --filters Name=tag:Name,Values=nextcloud Name=instance-state-name,Values=running \
  --query 'Reservations[].Instances[].InstanceId' --output text)

# Forward local port 8080 to port 8080 on the instance. Keep it running:
aws ssm start-session \
  --target "$INSTANCE_ID" \
  --document-name AWS-StartPortForwardingSession \
  --parameters '{"portNumber":["8080"],"localPortNumber":["8080"]}'
```

Then open <https://localhost:8080>. AIO serves the admin interface over HTTPS with a self-signed certificate, so accept the browser warning. The AIO setup page shows the initial admin password. The page shows that the Mastercontainer runs.
