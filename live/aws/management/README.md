# Management account

`live/aws/management/` holds the roots in the Management account. Some roots serve the whole account. The other roots belong to the Nextcloud environment, which hosts the Nextcloud instance, an arm64 EC2 instance that runs Nextcloud AIO. The instance type is `next_cloud_instance_type` in `nextcloud/variables.tf`. Ansible configures it over SSM only. For the terms, see [CONTEXT.md](./CONTEXT.md) and [Shared language](../../../CONTEXT-MAP.md#shared-language).

## Terraform roots

Each root keeps its state in `tf-state-scottishwidow-management`. All roots except `bootstrap` are in the `aws-management` stack.

These roots serve the whole account:

| Root | Stack component | State key | Owns |
| --- | --- | --- | --- |
| `bootstrap/` | None | `aws/management/bootstrap/terraform.tfstate` | The state bucket and its access-log bucket |
| [`organization/`](./organization/README.md) | `aws/management/organization` | `aws/management/organization/terraform.tfstate` | The organization and its Member accounts |
| [`identity-center/`](./identity-center/README.md) | `aws/management/identity-center` | `aws/management/identity-center/terraform.tfstate` | The IAM Identity Center permission sets and account assignments |
| `dns/` | `aws/management/dns` | `aws/management/dns/terraform.tfstate` | The public hosted zone, its records, and the IAM user for Certbot on the home Nextcloud |

These roots belong to Nextcloud:

| Root | Stack component | State key | Owns |
| --- | --- | --- | --- |
| `network/` | `aws/management/network` | `mgmt/network/terraform.tfstate` | The VPC, subnets, routes and internet gateway |
| `nextcloud/` | `aws/management/nextcloud` | `mgmt/nextcloud/terraform.tfstate` | The Nextcloud instance, its Elastic IP and security group, the backup policy and the scratch bucket |

`bootstrap` has no stack entry. Run it with plain Terraform, as in [Bootstrap a new state bucket](../../../README.md#bootstrap-a-new-state-bucket).

`nextcloud` finds the VPC and subnet through data sources. It does not read the `network` state.

`dns` finds the Elastic IP of the Nextcloud instance through its `Name` tag. It does not read the `nextcloud` state.

## Workflows

The workflows are in `stacks/workflows/nextcloud.yaml`. They need `AWS_PROFILE` and `AWS_MANAGEMENT_ACCOUNT_ID`. No workflow runs `organization` or `identity-center`.

| Workflow | Does |
| --- | --- |
| `apply` | Applies `network`, `nextcloud` and `dns`, in that order. |
| `configure` | Reads the scratch bucket from the `nextcloud` outputs, then runs `nextcloud-aio.yml`. |

There is no `destroy` and no `verify` workflow.

## Provisioning

Do the [prerequisites](../../../README.md#prerequisites) first. Run the commands in this section from the repository root.

1. Install the control-node prerequisites in [the Ansible README](./nextcloud/ansible/README.md#control-node-prerequisites).
2. Set `domain` in `nextcloud/secret.auto.tfvars`. Set the variables that have no default in `dns/variables.tf` in `dns/secret.auto.tfvars`. Git does not keep these files.
3. Provision:

   ```sh
   atmos workflow apply -f nextcloud
   ```

4. Configure:

   ```sh
   atmos workflow configure -f nextcloud
   ```

5. Verify the mastercontainer through an SSM port-forward. See [Verify the AIO mastercontainer](./nextcloud/ansible/README.md#verify-the-aio-mastercontainer).

To plan one root, run Atmos directly:

```sh
atmos terraform plan aws/management/nextcloud -s aws-management
```

## Teardown

There is no Teardown procedure for Nextcloud. The `dns` root must not be destroyed. See [Rules](#rules).

## Operation

- To run a playbook without the `configure` workflow, see [Run a playbook by hand](./nextcloud/ansible/README.md#run-a-playbook-by-hand).
- To open the AIO admin interface, see [Verify the AIO mastercontainer](./nextcloud/ansible/README.md#verify-the-aio-mastercontainer).

### Restore from a snapshot

A restore replaces the Nextcloud instance with a new one that starts from an image of a snapshot. The Elastic IP stays, so the DNS records do not change.

The replacement deletes the root volume of the live instance. Data that is newer than the snapshot is lost. To keep that data, make a snapshot of the live root volume first.

Do these steps from the repository root:

1. List the snapshots of the backup policy, and select one:

   ```sh
   aws ec2 describe-snapshots --owner-ids self \
     --filters Name=tag:Name,Values=nextcloud-backup Name=status,Values=completed \
     --query 'sort_by(Snapshots,&StartTime)[].[SnapshotId,StartTime]' --output table
   ```

2. Make an arm64 image from the snapshot, and wait until it is available:

   ```sh
   SNAPSHOT_ID=<snapshot-id>
   IMAGE_ID="$(aws ec2 register-image \
     --name "nextcloud-restore-$SNAPSHOT_ID" \
     --architecture arm64 \
     --virtualization-type hvm \
     --boot-mode uefi \
     --ena-support \
     --root-device-name /dev/sda1 \
     --block-device-mappings "DeviceName=/dev/sda1,Ebs={SnapshotId=$SNAPSHOT_ID,VolumeType=gp3}" \
     --query ImageId --output text)"
   aws ec2 wait image-available --image-ids "$IMAGE_ID"
   echo "$IMAGE_ID"
   ```

3. Set the image ID in `stacks/aws-management.yaml`:

   ```yaml
   aws/management/nextcloud:
     vars:
       next_cloud_image_id: <image-id>
   ```

4. Replace the instance. The `-replace` option is necessary, because the instance ignores image changes. Without it, the plan shows no change to the instance. Make sure that the plan replaces only the instance and changes the Elastic IP in place:

   ```sh
   atmos terraform apply aws/management/nextcloud -s aws-management -- \
     '-replace=module.next_cloud.aws_instance.ignore_ami[0]'
   ```

5. Wait until the user data script is complete. It runs again on the restored disk. It updates the packages and Docker, and does not change the Docker volumes that hold the Nextcloud data. If the session stops with `TargetNotConnected`, the SSM agent is not ready yet. Wait, then run the last command again.

   ```sh
   INSTANCE_ID="$(aws ec2 describe-instances \
     --filters Name=tag:Name,Values=nextcloud Name=instance-state-name,Values=running \
     --query 'Reservations[].Instances[].InstanceId' --output text)"
   aws ssm start-session --target "$INSTANCE_ID" \
     --document-name AWS-StartNonInteractiveCommand \
     --parameters '{"command":["cloud-init status --wait"]}'
   ```

6. Configure the instance:

   ```sh
   atmos workflow configure -f nextcloud
   ```

7. Check the restore:
   - The image of the instance is the image from step 2:

     ```sh
     aws ec2 describe-instances --instance-ids "$INSTANCE_ID" \
       --query 'Reservations[].Instances[].ImageId' --output text
     ```

   - All containers run in the AIO admin interface. See [Verify the AIO mastercontainer](./nextcloud/ansible/README.md#verify-the-aio-mastercontainer).
   - On the public domain, the certificate is valid, and you can log in, download a file and upload a file.

8. Remove `next_cloud_image_id` from the stack. This does not replace the instance. Then deregister the image, because AWS cannot delete a snapshot that an image uses:

   ```sh
   aws ec2 deregister-image --image-id "$IMAGE_ID"
   ```

## Rules

- The only transport to the instance is SSM. There is no SSH key and no inbound port 22.
- A change to `user_data` replaces the instance and deletes its root volume, which holds all Nextcloud data. The Elastic IP stays. The new instance starts from the image in `next_cloud_image_id`, or from the Canonical image when it has no value.
- The backup policy takes nightly EBS snapshots of the instance. The snapshot is the restore path. The `pg_dumpall` escape-hatch dump is not. See [Restore from a snapshot](#restore-from-a-snapshot).
- The domain registration in Route 53 Registrar holds the name servers of the hosted zone. Do not destroy the `dns` root.
- Certbot on the home Nextcloud owns the `_acme-challenge` TXT record. Do not declare it in `dns`.
- The key `mgmt/terraform.tfstate` holds no managed resources. No root uses it. Do not initialize a root on it. Keep the key and its object versions for recovery.

## Decisions

- [ADR-0001](../../../docs/adr/0001-ansible-over-ssm.md): Ansible over SSM
- [ADR-0002](../../../docs/adr/0002-self-host-nextcloud-on-t4g-small.md): Nextcloud AIO on a `t4g.small`
- [ADR-0003](../../../docs/adr/0003-ebs-snapshot-backups-via-dlm.md): EBS snapshot backups through DLM
- [ADR-0037](../../../docs/adr/0037-one-root-is-one-deployment-in-one-provider-scope.md): One root is one deployment in one Provider scope
