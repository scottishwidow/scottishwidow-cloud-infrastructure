# 37. One root is one deployment in one Provider scope

Date: 2027-01-02

## Status

Accepted. Replaces the state bucket decision of
[ADR-0031](./0031-the-estate-is-an-aws-organization-and-workloads-leave-the-management-account.md)
and the nested root decision of
[ADR-0032](./0032-identity-center-is-a-nested-root-with-a-custom-module.md).

## Context

The repository had no rule for what a root module is, or for how an AWS account or
a Hetzner project appears in a path. The word `management` was the name of the
Nextcloud environment and of an AWS account. A state key did not follow from the
path of its root. The `identity-center` root was in the directory of a different
root.

ADR-0031 moves the workloads to the Development account and keeps the Terraform
state buckets in the Management account. A root in the Development account then
needs the credentials of two accounts for one run.

Hetzner Object Storage was an option for the Hetzner state. It does not support
conditional PUT on versioned buckets. Hetzner lists this on its
[supported actions](https://docs.hetzner.com/storage/object-storage/supported-actions/)
page. The `use_lockfile` option of the S3 backend needs conditional PUT. Thus state
versioning and state locking cannot work together in that store.

## Decision

A **Provider scope** is the unit that isolates resources and credentials in one
provider: an AWS account, a Hetzner project, an Azure subscription or a Google
Cloud project.

- **Root module.** One root is one deployment: one state, one lifecycle, and
  resources in one Provider scope. A root can read from another scope. Shared code
  is in `modules/`.
- **Path.** The path of a root is `live/<provider>/<scope>/<workload>/<root>`. A
  root that serves the whole scope has no workload level. There is no region level
  while there is one region.
- **Stack.** Each Provider scope has one Atmos stack, `<provider>-<scope>`.
- **Workflow.** Each workload has one workflow file. Each step sets its stack.
- **State.** Each AWS account has one state bucket, in that account. Hetzner state
  is in the bucket of the Workloads account. The state key is the root path without
  `live/`, plus `/terraform.tfstate`.

The Development account of ADR-0031 has the name Workloads account. The workloads of
every environment go to it. The DNS zone stays in the Management account.

## Consequences

- The path of a root tells its provider, its Provider scope, its workload and its
  state key.
- One AWS profile is sufficient for a run of an AWS root.
- A new provider needs no new layout.
- The state of all workloads is in the same account as the Hunt Host, which parses
  hostile content. IAM is the only boundary. This is an accepted risk.
- A root that is not at its path, stack or state key yet gets them when its workload
  moves to the Workloads account.
