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

## Rules

- The only transport to the instance is SSM. There is no SSH key and no inbound port 22.
- A change to `user_data` replaces the instance. The Elastic IP stays.
- The backup policy takes nightly EBS snapshots of the instance. The snapshot is the restore path. The `pg_dumpall` escape-hatch dump is not.
- The domain registration in Route 53 Registrar holds the name servers of the hosted zone. Do not destroy the `dns` root.
- Certbot on the home Nextcloud owns the `_acme-challenge` TXT record. Do not declare it in `dns`.
- The key `mgmt/terraform.tfstate` holds no managed resources. No root uses it. Do not initialize a root on it. Keep the key and its object versions for recovery.

## Decisions

- [ADR-0001](../../../docs/adr/0001-ansible-over-ssm.md): Ansible over SSM
- [ADR-0002](../../../docs/adr/0002-self-host-nextcloud-on-t4g-small.md): Nextcloud AIO on a `t4g.small`
- [ADR-0003](../../../docs/adr/0003-ebs-snapshot-backups-via-dlm.md): EBS snapshot backups through DLM
- [ADR-0037](../../../docs/adr/0037-one-root-is-one-deployment-in-one-provider-scope.md): One root is one deployment in one Provider scope
