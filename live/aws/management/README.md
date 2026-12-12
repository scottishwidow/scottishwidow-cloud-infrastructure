# Management

The Management environment is the `management` AWS environment. It hosts the Nextcloud instance, a `t4g.small` EC2 instance that runs Nextcloud AIO. Ansible configures it over SSM only. For the terms, see [CONTEXT.md](./CONTEXT.md).

## Terraform roots

Each root keeps its state in `tf-state-scottishwidow-management`.

| Root | Stack component | State key | Owns |
| --- | --- | --- | --- |
| `bootstrap/` | None | `mgmt/bootstrap/terraform.tfstate` | The state bucket and its access-log bucket |
| `network/` | `aws/management/network` | `mgmt/network/terraform.tfstate` | The VPC, subnets, routes and internet gateway |
| `nextcloud/` | `aws/management/nextcloud` | `mgmt/nextcloud/terraform.tfstate` | The Nextcloud instance, its Elastic IP and security group, the backup policy and the scratch bucket |
| `dns/` | `aws/management/dns` | `mgmt/dns/terraform.tfstate` | The public hosted zone, its records, and the IAM user for Certbot on the home Nextcloud |

`bootstrap` has no stack entry. Run it with plain Terraform, as in [Bootstrap a new state bucket](../../../README.md#bootstrap-a-new-state-bucket).

`nextcloud` finds the VPC and subnet through data sources. It does not read the `network` state.

`dns` finds the Elastic IP of the Nextcloud instance through its `Name` tag. It does not read the `nextcloud` state.

## Workflows

The workflows are in `stacks/workflows/aws-management.yaml`. They need `AWS_PROFILE`.

| Workflow | Does |
| --- | --- |
| `apply` | Applies `network`, `nextcloud` and `dns`, in that order. |
| `configure` | Reads the scratch bucket from the `nextcloud` outputs, then runs `nextcloud-aio.yml`. |

There is no `destroy` and no `verify` workflow.

## Provisioning

Do the [prerequisites](../../../README.md#prerequisites) first.

1. Install the control-node prerequisites in [the Ansible README](./nextcloud/ansible/README.md#control-node-prerequisites).
2. Set `domain` in `nextcloud/secret.auto.tfvars`. Set the variables that have no default in `dns/variables.tf` in `dns/secret.auto.tfvars`. Git does not keep these files.
3. Provision:

   ```sh
   atmos workflow apply -f aws-management
   ```

4. Configure:

   ```sh
   atmos workflow configure -f aws-management
   ```

5. Verify the mastercontainer through an SSM port-forward. See [Verify the AIO mastercontainer](./nextcloud/ansible/README.md#verify-the-aio-mastercontainer).

To plan one root, run Atmos directly:

```sh
atmos terraform plan aws/management/nextcloud -s aws-management
```

## Rules

- The only transport to the instance is SSM. There is no SSH key and no inbound port 22.
- A change to `user_data` replaces the instance. The Elastic IP stays.
- The backup policy takes nightly EBS snapshots of the instance. The snapshot is the restore path. The `pg_dumpall` escape-hatch dump is not.
- The Route 53 Registrar created the hosted zone, and the domain registration holds its name servers. Do not destroy the `dns` root.
- Certbot on the home Nextcloud owns the `_acme-challenge` TXT record. Do not declare it in `dns`.
- Do not initialize a root on the retired key `mgmt/terraform.tfstate`. It belonged to the old parent root and has no managed resources. Keep the key and its object versions as recovery history.

## Decisions

- [ADR-0001](../../../docs/adr/0001-ansible-over-ssm.md): Ansible over SSM
- [ADR-0002](../../../docs/adr/0002-self-host-nextcloud-on-t4g-small.md): Nextcloud AIO on a `t4g.small`
- [ADR-0003](../../../docs/adr/0003-ebs-snapshot-backups-via-dlm.md): EBS snapshot backups through DLM
