# Management

The `management` AWS environment hosts the Nextcloud instance. See [ADR-0002](../../../docs/adr/0002-self-host-nextcloud-on-t4g-small.md). Ansible configures it over SSM only. For the terms, see [CONTEXT.md](./CONTEXT.md).

## Terraform roots

Each root keeps its state in `tf-state-scottishwidow-management`.

| Root | Stack component | State key | Owns |
| --- | --- | --- | --- |
| `bootstrap/` | None | `mgmt/bootstrap/terraform.tfstate` | The state bucket and its access-log bucket |
| `network/` | `aws/management/network` | `mgmt/network/terraform.tfstate` | The VPC, subnets, routes and internet gateway |
| `nextcloud/` | `aws/management/nextcloud` | `mgmt/nextcloud/terraform.tfstate` | The Nextcloud instance, its Elastic IP and security group, the Backup policy and the Scratch bucket |
| `dns/` | `aws/management/dns` | `mgmt/dns/terraform.tfstate` | The public hosted zone, its records, and the IAM user for Certbot on the home Nextcloud |

`bootstrap` has no stack entry. Run it with plain Terraform, as in [Bootstrap a new state bucket](../../../README.md#bootstrap-a-new-state-bucket).

## Workflows

The workflows are in `stacks/workflows/aws-management.yaml`. They need `AWS_PROFILE`.

| Workflow | Does |
| --- | --- |
| `apply` | Applies `network`, `nextcloud` and `dns`, in that order. |
| `configure` | Reads the Scratch bucket from the `nextcloud` outputs, then runs `nextcloud-aio.yml`. |

## Provisioning

Do the [prerequisites](../../../README.md#prerequisites) first. Run the commands in this section from the repository root.

1. Install the Control node prerequisites in [the Ansible README](./nextcloud/ansible/README.md#control-node-prerequisites).
2. Set `domain` in `nextcloud/secret.auto.tfvars`. Set the variables that have no default in `dns/variables.tf` in `dns/secret.auto.tfvars`. Git does not keep these files.
3. Provision and configure:

   ```sh
   atmos workflow apply -f aws-management
   atmos workflow configure -f aws-management
   ```

4. Verify the Mastercontainer through an SSM port-forward. See [Verify the AIO Mastercontainer](./nextcloud/ansible/README.md#verify-the-aio-mastercontainer).

## Teardown

There is no Teardown procedure. See [Rules](#rules).

## Rules

- A change to `user_data` replaces the instance. The Elastic IP stays.
- Restore from an EBS snapshot, not from the Escape-hatch dump. See [ADR-0003](../../../docs/adr/0003-ebs-snapshot-backups-via-dlm.md).
- The domain registration in Route 53 Registrar holds the name servers of the hosted zone. Do not destroy the `dns` root.
- Certbot on the home Nextcloud owns the `_acme-challenge` TXT record. Do not declare it in `dns`.
- The key `mgmt/terraform.tfstate` holds no managed resources. No root uses it. Do not initialize a root on it. Keep the key and its object versions for recovery.
