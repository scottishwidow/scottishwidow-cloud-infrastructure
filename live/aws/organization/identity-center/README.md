# Identity Center

The `identity-center` root owns the permission sets and the account assignments of IAM Identity Center. For the environment, see the [Organization README](../README.md). For the terms, see [Shared language](../../../../CONTEXT-MAP.md#shared-language).

| Item | Value |
| --- | --- |
| Stack component | `aws/organization/identity-center` |
| Stack | `aws-organization` |
| State key | `organization/identity-center/terraform.tfstate` in `tf-state-scottishwidow-management` |
| Providers | `aws` |

## Resources

The root uses the [`identity_center` module](../../../../modules/identity_center/).

| Resource | Owns |
| --- | --- |
| Permission sets | The permission sets in `local.permission_sets` of `main.tf`, with their AWS managed policy attachments |
| Account assignments | Each permission set on each account of the organization, for the group in `administrators_group_name` |

The root finds the IAM Identity Center instance and the group with data sources. Users, groups, group memberships and the identity source are manual. The root does not own them.

The stack reads `management_account_id` and `member_account_ids` from the outputs of the [`organization` root](../README.md). Apply the `organization` root first.

## Outputs

| Output | Value |
| --- | --- |
| `permission_set_arns` | ARNs of the permission sets, keyed by permission set name |

## Provisioning

The permission sets and their policy attachments exist. The import blocks in `imports.tf` import them. The import blocks do nothing after the first apply.

Do these steps from the repository root, with credentials of the Management account:

1. In the IAM Identity Center console, make sure that the group `Administrators` exists and has each administrator as a member.
2. Plan:

   ```sh
   atmos terraform plan aws/organization/identity-center -s aws-organization
   ```

   Make sure that the plan imports 2 permission sets and 2 policy attachments, changes only the tags of the permission sets, adds the group assignments on each account, and destroys nothing.

3. Apply:

   ```sh
   atmos terraform apply aws/organization/identity-center -s aws-organization
   ```

4. Sign in to the AWS access portal. Make sure that each account shows both permission sets, and that each permission set opens a session.
5. In the console, remove each assignment that this root does not own: each direct user assignment, and each assignment to a group other than `Administrators`.

## Operation

To give access to a person, add the user to the group in the console. Do not change this root.

A new Member account gets each permission set when the `organization` root has the account. Plan and apply this root after the `organization` root.

## Rules

- Assign permission sets to groups only. The module has no input for a user assignment.
- The permission sets have `prevent_destroy`. A rename of a permission set fails the plan.
- Do not change a permission set in the console. The next plan reverts the change.

## Decisions

- [ADR-0032](../../../../docs/adr/0032-identity-center-is-a-nested-root-with-a-custom-module.md): IAM Identity Center is a nested root with a custom module
