# 31. The estate is an AWS Organization and workloads leave the Management account

Date: 2026-12-19

## Status

Accepted. [ADR-0037](./0037-one-root-is-one-deployment-in-one-provider-scope.md) replaces the state bucket decision.

## Context

[ADR-0018](./0018-the-corpus-is-an-s3-bucket-in-the-shared-aws-account.md)
says that the estate has one AWS account. That is no longer true. The account
owns an AWS Organization, and the organization has a second account, the
Development account. The first account is the Management account of the
organization.

The Management account holds the Terraform state buckets, Nextcloud, the
Corpus and the Hunt Host. AWS advises that the management account of an
organization holds no workloads. Service control policies and resource control
policies do not apply to the management account. An organization cannot make a
different account its management account.

ADR-0018 also says that a dedicated account is the correct boundary for hostile
telemetry.

## Decision

The estate is an AWS Organization. The `organization` root in
`live/aws/organization/` holds it as code, through the custom `organization`
module in `modules/organization/`. terraform-aws-modules has no module for AWS
Organizations. The community modules are unmaintained, or each manages only one
account.

The Management account holds the organization and the Terraform state buckets.
Workloads do not belong in it. The workloads of every environment move to the
Development account. Until they move, the workloads in the Management account
are an accepted risk.

This decision replaces the "one AWS account" context of ADR-0018. The decision
of ADR-0018 stays in force until the Corpus moves.

## Consequences

- No service control policy or resource control policy can limit the workloads
  while they are in the Management account.
- An IAM mistake in the Management account can expose the organization and the
  workloads together.
- The Nextcloud environment has the name `management`, but the Management account
  is a different thing. The environment gets a new name when it moves.
- One account for each environment is the next step after the move. A dedicated
  account for the Honeynet gives the account boundary that ADR-0018 asks for.
