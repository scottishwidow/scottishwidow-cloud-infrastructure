# Organization

The Organization environment has two roots in the [Management account](../README.md). It holds the AWS Organization that the Management account owns, the Member accounts of the organization, and the IAM Identity Center access to each account. For the terms, see [Shared language](../../../../CONTEXT-MAP.md#shared-language).

## Terraform roots

Each root keeps its state in `tf-state-scottishwidow-management`. Both roots are in the `aws-management` stack.

| Root | Stack component | State key | Owns |
| --- | --- | --- | --- |
| `organization/` | `aws/management/organization` | `aws/management/organization/terraform.tfstate` | The organization, its policy types, its trusted services and its Member accounts |
| [`identity-center/`](../identity-center/README.md) | `aws/management/identity-center` | `aws/management/identity-center/terraform.tfstate` | The IAM Identity Center permission sets and account assignments |

The `identity-center` root reads the outputs of the `organization` root. Apply the `organization` root first.

The `organization` root uses the [`organization` module](../../../../modules/organization/). The `management_account_id` output gives the ID of the Management account.

| Output | Value |
| --- | --- |
| `organization_id` | ID of the organization |
| `management_account_id` | ID of the Management account |
| `root_id` | ID of the organization root |
| `account_ids` | IDs of the Member accounts, keyed like the `accounts` map |

## Workflows

There is no workflow. Use `atmos terraform` on each root.

## Provisioning

The organization and the Workloads account exist. Terraform imports them. It does not create them.

Do the [prerequisites](../../../../README.md#prerequisites) first. The credentials must belong to the Management account.

1. Set the variables that have no default in `variables.tf` in `secret.auto.tfvars`. Git does not keep this file.
2. Find the organization ID and the account IDs:

   ```sh
   aws organizations describe-organization --query Organization.Id --output text
   aws organizations list-accounts --query 'Accounts[].[Name,Id]' --output table
   ```

3. From the repository root, import the organization and each Member account:

   ```sh
   atmos terraform import aws/management/organization -s aws-management \
     'module.organization.aws_organizations_organization.this' <organization-id>

   atmos terraform import aws/management/organization -s aws-management \
     'module.organization.aws_organizations_account.this["workloads"]' <workloads-account-id>
   ```

4. Plan, and make sure that the plan changes only tags:

   ```sh
   atmos terraform plan aws/management/organization -s aws-management
   ```

5. Apply:

   ```sh
   atmos terraform apply aws/management/organization -s aws-management
   ```

6. Provision the `identity-center` root. See [Provisioning](../identity-center/README.md#provisioning) in its README.

## Teardown

There is no Teardown. Both roots are Durable roots. The organization, each Member account and each permission set have `prevent_destroy`.

## Operation

To add a Member account, add an entry to the `accounts` map in `main.tf`. The map key is the account name. Put its root user email in `secret.auto.tfvars`. Then plan and apply the `organization` root. Then plan and apply the `identity-center` root, which gives the group access to the new account.

A plan that replaces an account fails on `prevent_destroy`. A changed map key without a `moved` block, or a wrong email in `secret.auto.tfvars`, causes this. Make the key and the email match the live account.

To stop managing a Member account and keep it in the organization, do these steps from the repository root:

1. Remove the entry of the account from the `accounts` map.
2. Remove the account from the state:

   ```sh
   atmos terraform state rm aws/management/organization -s aws-management \
     'module.organization.aws_organizations_account.this["<key>"]'
   ```

3. Plan, and make sure that the plan has no change.

## Rules

- Do not put the Management account in the `accounts` map.
- Do not put workloads in the Management account.
- The module ignores changes to `role_name` and `iam_user_access_to_billing`. The comment in [`main.tf` of the module](../../../../modules/organization/main.tf) gives the reason.
- IAM Identity Center is not in the `organization` root. It is in the [`identity-center` root](../identity-center/README.md).

## Decisions

- [ADR-0031](../../../../docs/adr/0031-the-estate-is-an-aws-organization-and-workloads-leave-the-management-account.md): The estate is an AWS Organization and workloads leave the Management account
- [ADR-0032](../../../../docs/adr/0032-identity-center-is-a-nested-root-with-a-custom-module.md): IAM Identity Center is a nested root with a custom module
- [ADR-0037](../../../../docs/adr/0037-one-root-is-one-deployment-in-one-provider-scope.md): One root is one deployment in one Provider scope
