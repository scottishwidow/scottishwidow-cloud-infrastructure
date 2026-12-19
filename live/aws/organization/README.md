# Organization

The Organization environment is the `organization` AWS environment. It holds the AWS Organization that the Management account owns, and the Member accounts of the organization. For the terms, see [Shared language](../../../CONTEXT-MAP.md#shared-language).

## Terraform roots

The environment has one root, this directory. It keeps its state in `tf-state-scottishwidow-management`.

| Root | Stack component | State key | Owns |
| --- | --- | --- | --- |
| `organization/` | `aws/organization` | `organization/terraform.tfstate` | The organization, its policy types, its trusted services and its Member accounts |

The root uses the [`organization` module](../../../modules/organization/). The Management account is not in the `accounts` map. The `management_account_id` output gives its ID.

| Output | Value |
| --- | --- |
| `organization_id` | ID of the organization |
| `management_account_id` | ID of the Management account |
| `root_id` | ID of the organization root |
| `account_ids` | IDs of the Member accounts, keyed like the `accounts` map |

## Workflows

There is no workflow. Use `atmos terraform` on the one root.

## Provisioning

The organization and the Development account exist. Terraform imports them. It does not create them.

Do the [prerequisites](../../../README.md#prerequisites) first. The credentials must belong to the Management account.

1. Set the variables that have no default in `variables.tf` in `secret.auto.tfvars`. Git does not keep this file.
2. Find the organization ID and the account IDs:

   ```sh
   aws organizations describe-organization --query Organization.Id --output text
   aws organizations list-accounts --query 'Accounts[].[Name,Id]' --output table
   ```

3. From the repository root, import the organization and each Member account:

   ```sh
   atmos terraform import aws/organization -s aws-organization \
     'module.organization.aws_organizations_organization.this' <organization-id>

   atmos terraform import aws/organization -s aws-organization \
     'module.organization.aws_organizations_account.this["development"]' <development-account-id>
   ```

4. Plan, and make sure that the plan changes only tags:

   ```sh
   atmos terraform plan aws/organization -s aws-organization
   ```

5. Apply:

   ```sh
   atmos terraform apply aws/organization -s aws-organization
   ```

## Teardown

There is no Teardown. The root is a Durable root. The organization and each Member account have `prevent_destroy`.

## Operation

To add a Member account, add an entry to the `accounts` map in `main.tf`. Put its root user email in `secret.auto.tfvars`. Then plan and apply.

## Rules

- Do not put the Management account in the `accounts` map.
- Do not put workloads in the Management account.
- AWS does not return `role_name` or `iam_user_access_to_billing` of an account. A change to either attribute replaces the account, so the module ignores changes to them.
- IAM Identity Center is not in this root.

## Decisions

- [ADR-0031](../../../docs/adr/0031-the-estate-is-an-aws-organization-and-workloads-leave-the-management-account.md): The estate is an AWS Organization and workloads leave the Management account
