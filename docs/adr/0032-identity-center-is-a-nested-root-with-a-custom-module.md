# 32. IAM Identity Center is a nested root with a custom module

Date: 2026-12-20

## Status

Accepted. [ADR-0037](./0037-one-root-is-one-deployment-in-one-provider-scope.md) replaces the nested root decision.

## Context

The organization has trusted access for IAM Identity Center. Its permission
sets and account assignments were manual. They give access to every account of
the organization, so they belong to the Organization environment.

The `organization` root is the directory `live/aws/organization/` itself. Every
other environment keeps each root in a subdirectory of the environment
directory. The `organization` root holds only the organization, its policy
types, its trusted services and its Member accounts.

terraform-aws-modules has no module for IAM Identity Center. The
`aws-ia/iam-identity-center/aws` module had no release for 14 months. Its
support for existing users and groups is broken, and the fixes are open pull
requests.

## Decision

IAM Identity Center has its own root, `identity-center`, in a subdirectory of
the `organization` root directory. Terraform reads only the files in the
directory of a root, so the two roots do not share configuration. The
`organization` root stays where it is.

The root uses the custom `identity_center` module in `modules/identity_center/`.
The module owns permission sets, their AWS managed policy attachments and
account assignments to groups. It has no input for a user assignment.

Users, groups, group memberships and the identity source stay manual.

## Consequences

- The `organization` root keeps its path, its stack component and its state key.
- The `organization` root directory holds a second root. A tool that treats each
  directory as one root must skip the subdirectory.
- The repository maintains the `identity_center` module.
- Access changes through group membership, not through a change to this root.
- A Member account gets every permission set when the `organization` root
  output `account_ids` includes it.
