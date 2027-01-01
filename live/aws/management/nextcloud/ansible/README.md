# Nextcloud Ansible

Ansible configures the Nextcloud instance through the SSM connection only. See [ADR-0001](../../../../../docs/adr/0001-ansible-over-ssm.md). For the terms, see [CONTEXT.md](../../CONTEXT.md).

## Control-node prerequisites

The Control node needs:

- [AWS CLI v2](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html).
- The [Session Manager plugin](https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager-working-with-install-plugin.html).
- `boto3` and `botocore`, in the Python environment that runs Ansible.
- AWS credentials with `ec2:DescribeInstances`, permission to start SSM sessions, and `s3:PutObject`, `s3:GetObject` and `s3:DeleteObject` on the Scratch bucket. The instance role needs no S3 permission.

## Configure

From the repository root, run `playbooks/nextcloud-aio.yml` through the workflow:

```sh
atmos workflow configure -f aws-management
```

The order of the roles in the playbook is necessary. Without swap, the AIO stack can use all memory, so `system_swap` runs first. `nextcloud_pg_dump` runs last, because it needs the database container.

Ansible selects no optional AIO containers. Select them in the AIO admin interface. The Mastercontainer keeps the selection in its volume. AIO requires the volume name in `nextcloud_aio_config_volume`, so do not change it.

## Run a playbook by hand

Start in the repository root. `ping.yml` tests the tag discovery, the SSM connection and the file transfer:

```sh
atmos terraform init aws/management/nextcloud -s aws-management
export SSM_SCRATCH_BUCKET="$(atmos terraform output aws/management/nextcloud -s aws-management --skip-init -- -raw ssm_scratch_bucket_name)"
export AWS_REGION="$(atmos terraform output aws/management/nextcloud -s aws-management --skip-init -- -raw ssm_scratch_bucket_region)"

cd live/aws/management/nextcloud/ansible

ansible-galaxy collection install -r requirements.yml
ansible-playbook playbooks/ping.yml
```

## Verify the AIO Mastercontainer

The admin interface binds to localhost on the instance. To reach it, forward a port over SSM. Start in any directory:

```sh
INSTANCE_ID=$(aws ec2 describe-instances \
  --filters Name=tag:Name,Values=nextcloud Name=instance-state-name,Values=running \
  --query 'Reservations[].Instances[].InstanceId' --output text)

aws ssm start-session \
  --target "$INSTANCE_ID" \
  --document-name AWS-StartPortForwardingSession \
  --parameters '{"portNumber":["8080"],"localPortNumber":["8080"]}'
```

Then open <https://localhost:8080>. The certificate is self-signed, so accept the browser warning. The AIO setup page shows the initial admin password.
