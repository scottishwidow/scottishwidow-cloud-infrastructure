# 39. The Corpus is in the Workloads account

Date: 2027-01-02

## Status

Accepted. Replaces [ADR-0018](./0018-the-corpus-is-an-s3-bucket-in-the-shared-aws-account.md).

## Context

ADR-0018 put the Corpus in the only AWS account of the estate, and made IAM the
boundary between the Corpus and the other workloads. The estate is now an AWS
Organization, and workloads do not belong in the Management account. See
[ADR-0031](./0031-the-estate-is-an-aws-organization-and-workloads-leave-the-management-account.md)
and [ADR-0037](./0037-one-root-is-one-deployment-in-one-provider-scope.md).

The Hunt Host reads the Corpus. It parses content that an attacker controls.

A dedicated Honeynet account gives an account boundary around hostile telemetry. It
also needs one more account, profile and state bucket to operate.

## Decision

The Corpus is an S3 bucket in the Workloads account, in `eu-central-1`. The Address
Registry, the Sensor writer role and the Hunt Host are in the same account.

IAM is the boundary between the Corpus and the other workloads in that account. There
is no account boundary between them. This is an accepted risk.

The Hunt Host has its own VPC and shares no network with another workload. The reason
is trust separation, not cost.

## Consequences

- An IAM mistake in the Honeynet cannot expose the organization, IAM Identity Center
  or the DNS zone. They are in the Management account.
- Service control policies and resource control policies can limit the Corpus and the
  Hunt Host.
- An IAM mistake in the Workloads account can expose the Corpus and the Terraform
  state of every workload there.
- The bucket names contain the account ID, so a move to a different account gives the
  Corpus a new name.
