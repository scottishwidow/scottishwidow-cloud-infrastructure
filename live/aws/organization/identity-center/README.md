# Identity Center

The `identity-center` root owns the permission sets and the account assignments of IAM Identity Center. For the environment, see the [Organization README](../README.md). For the terms, see [Shared language](../../../../CONTEXT-MAP.md#shared-language).

The root assigns each permission set on each account of the organization to one group. Users, groups, group memberships and the identity source are manual. The root does not own them.

## Provisioning

Do these steps from the repository root, with credentials of the Management account:

1. In the IAM Identity Center console, make sure that the group `Administrators` exists and has each administrator as a member.
2. Plan. Make sure that the plan shows no changes:

   ```sh
   atmos terraform plan aws/organization/identity-center -s aws-organization
   ```

3. Apply:

   ```sh
   atmos terraform apply aws/organization/identity-center -s aws-organization
   ```

4. Sign in to the AWS access portal. Make sure that each account shows both permission sets, and that each permission set opens a session.
5. In the console, remove each assignment that this root does not own: each direct user assignment, and each assignment to a group other than `Administrators`.

## Operation

To give access to a person, add the user to the group in the console. Do not change this root.

After you add a Member account to the `organization` root, plan and apply this root.

## Rules

- Assign permission sets to groups only. The module has no input for a user assignment.
- The permission sets have `prevent_destroy`. A rename of a permission set fails the plan.
- Do not change a permission set in the console. The next plan reverts the change.
