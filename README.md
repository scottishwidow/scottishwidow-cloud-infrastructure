# scottishwidow-infrastructure

## Environments

The documentation of each environment tells how to provision, configure, verify and destroy it.

| Environment | Path | Stack | Documentation |
| --- | --- | --- | --- |
| Organization | `live/aws/management/organization`, `live/aws/management/identity-center` | `aws-management` | [Organization](./live/aws/management/organization/README.md) |
| Nextcloud | `live/aws/management/network`, `live/aws/management/nextcloud` | `aws-management` | [Management account](./live/aws/management/README.md) |
| Honeynet | `live/hetzner/honeynet`, `live/aws/workloads/honeynet` | `hetzner-honeynet`, `aws-workloads` | [Honeynet](./live/hetzner/honeynet/README.md) |

The `bootstrap` and `dns` roots in `live/aws/management/` serve the whole Management account. See [Management account](./live/aws/management/README.md#terraform-roots). The `bootstrap` root in `live/aws/workloads/` serves the whole Workloads account.

For the terms and the relations between the environments, see [CONTEXT-MAP.md](./CONTEXT-MAP.md).

## Root modules

Each new root obeys these rules. For the reasons, see [ADR-0037](./docs/adr/0037-one-root-is-one-deployment-in-one-provider-scope.md). For the term Provider scope, see [Shared language](./CONTEXT-MAP.md#shared-language).

| Subject | Rule |
| --- | --- |
| Root module | One root is one deployment: one state, one lifecycle, and resources in one Provider scope. A root can read from another scope. Shared code is in `modules/`. |
| Path | `live/<provider>/<scope>/<workload>/<root>`. A root that serves the whole scope has no workload level. There is no region level while there is one region. |
| Stack | One Atmos stack for each Provider scope, with the name `<provider>-<scope>`. |
| Workflow | One workflow file for each workload, with the name of the workload. Each step sets its stack. |
| State | One state bucket for each AWS account, in that account. Hetzner state goes in the bucket of the Workloads account. The key is the root path without `live/`, plus `/terraform.tfstate`. |

These roots do not obey all the rules:

- `live/aws/management/network` and `live/aws/management/nextcloud` have no workload level, and their state keys do not follow the path.
- `live/hetzner/bootstrap` has resources in the Management account, and its state is local.

## Prerequisites

### Tools

- Terraform 1.10 or later, and earlier than 2.0. The S3 backends use `use_lockfile`, which needs 1.10. The exact constraint of each root is `required_version` in its `versions.tf`.
- Atmos, at the exact version in `version.constraint.require` of `atmos.yaml`. Atmos stops on another version.
- Ansible, to configure the hosts.
- uv, to run the pytest checks of the Honeynet. It installs the Python version in `.python-version` and the packages in `uv.lock` of `live/hetzner/honeynet/ansible`.
- OpenSSL 3, for the Sensor CA of the Honeynet.

### AWS credentials

The Terraform roots keep their state in S3 buckets in `eu-central-1`:

| Roots | State bucket |
| --- | --- |
| `bootstrap`, `organization`, `identity-center` and `dns` in `live/aws/management/` | `tf-state-scottishwidow-management`, keys under `aws/management/` |
| `network` and `nextcloud` in `live/aws/management/` | `tf-state-scottishwidow-management`, keys under `mgmt/` |
| `live/aws/workloads/bootstrap` | `tf-state-scottishwidow-workloads`, keys under `aws/workloads/bootstrap/` |
| `live/aws/workloads/honeynet/*` | `tf-state-scottishwidow-workloads`, keys under `aws/workloads/honeynet/` |
| `live/hetzner/honeynet/*` | `tf-state-scottishwidow-workloads`, keys under `hetzner/honeynet/` |

`live/hetzner/bootstrap` keeps its state locally.

The credentials must be able to read, write and delete objects in the bucket, including the `.tflock` lock file.

```sh
export AWS_PROFILE=<profile>
export AWS_MANAGEMENT_ACCOUNT_ID=<management-account-id>
export AWS_WORKLOADS_ACCOUNT_ID=<workloads-account-id>
```

Each account ID has 12 digits. The roots in `live/aws/management/` and `live/hetzner/bootstrap` deploy to the Management account. The roots in `live/aws/workloads/` deploy to the Workloads account. `AWS_PROFILE` must be a profile of the account that holds the root and its state. For the Honeynet, the Hetzner roots included, that is the Workloads account. The AWS provider of each root refuses every other account. The stacks give the ID to Terraform as `aws_account_id`. Do not put an account ID in Git.

The `bootstrap` roots `live/aws/management/bootstrap`, `live/aws/workloads/bootstrap` and `live/hetzner/bootstrap` have no stack entry. For these roots, give the ID to Terraform directly. For `live/aws/management/bootstrap` and `live/hetzner/bootstrap`:

```sh
export TF_VAR_aws_account_id="$AWS_MANAGEMENT_ACCOUNT_ID"
```

For `live/aws/workloads/bootstrap`, use a profile of the Workloads account:

```sh
export AWS_PROFILE=<workloads-profile>
export TF_VAR_aws_account_id="$AWS_WORKLOADS_ACCOUNT_ID"
```

### Hetzner Cloud tokens

The Honeynet has its own Hetzner Cloud project and API token with Read & Write permission:

```sh
export HONEYNET_HCLOUD_TOKEN=<token>
```

The `hetzner-honeynet` stack gives the token to each of its roots as `HCLOUD_TOKEN`, in the `env:` section of the stack file. In the `aws-workloads` stack, only `sensor_writer` gets the token, because it reads a Hetzner primary IP. Atmos ignores an `HCLOUD_TOKEN` that the shell already exports.

### Bootstrap a new state bucket

A bootstrap root can create its state bucket and keep its own state in that bucket. When the bucket does not exist yet, Terraform cannot initialize the S3 backend. Do these steps in this sequence:

1. Set the [AWS credentials and the account ID](#aws-credentials). In the bootstrap root, set the bucket and key in the `backend "s3"` block.
2. Create `backend_override.tf` in the bootstrap root. Git ignores this file.

   ```hcl
   terraform {
     backend "local" {}
   }
   ```

3. Create the bucket with local state:

   ```sh
   terraform init
   terraform apply
   ```

4. Delete `backend_override.tf`. Then move the local state to the bucket:

   ```sh
   terraform init -migrate-state
   ```

Do not do these steps when the bucket exists. Use `terraform init` and `terraform apply` as usual.

### Hetzner bootstrap

`live/hetzner/bootstrap` owns the bucket `tf-state-scottishwidow-hetzner` in the Management account. It keeps its state locally. No root uses that bucket as its backend, so no environment needs this root. To apply a change to it, set the [AWS credentials and the account ID](#aws-credentials) of the Management account:

```sh
cd live/hetzner/bootstrap
terraform apply
```

## Atmos

Atmos orchestrates each root through a stack, in `atmos.yaml` and `stacks/`. Atmos workflows in `stacks/workflows/` own the apply and destroy order of a workload. Each workflow file has the name of its workload, and each step sets its stack. Run Atmos from the repository root, where `atmos.yaml` is:

```sh
atmos workflow <workflow> -f <workload>
```

The documentation of each environment lists its workflows. Obey these rules for all stacks:

- Each workflow stops before Terraform runs if `AWS_PROFILE`, the account ID or the Hetzner token that it needs is not set.
- `apply` and `destroy` ask for confirmation at each root.
- `apply` ends after the last Terraform root. Run `configure` and `verify` separately.
- There is no `plan` workflow. A root reads earlier roots with data sources, so its plan does not show changes that are not yet applied to those roots. Plan one root at a time:

  ```sh
  atmos terraform plan <component> -s <stack>
  ```

- No workflow turns off delete protection. Turn off the protection and apply that root before a `destroy` workflow. A protected resource stops the destroy at its root.
- Stack files are the only source of Terraform variable values. Only secrets and the account ID come from `TF_VAR_*` or the environment.

The state bucket `bootstrap` roots, `live/aws/management/bootstrap`, `live/aws/workloads/bootstrap` and `live/hetzner/bootstrap`, have no stack entry. Run them with plain Terraform, as in [Bootstrap a new state bucket](#bootstrap-a-new-state-bucket).

## Releases

The repository has one version. The [`Release` workflow](./.github/workflows/release-please.yml) runs release-please on each push to `main`. It calculates the next version from the commits since the last release, and keeps one release PR open. The title rules are in the Git section of [AGENTS.md](./AGENTS.md#git).

| PR title | Next version |
| --- | --- |
| Any type with `!`, for a [Breaking change](./CONTEXT-MAP.md#shared-language) | Major |
| `feat` | Minor |
| `fix`, `perf`, `revert` | Patch |
| `refactor`, `docs`, `ci`, `test`, `chore` | No release |

The largest change since the last release sets the version. Commits that cause no release go out with the next release, and the release notes do not list them.

### Publish a release

1. Open the release PR, `chore(main): release <version>`, and examine the version and the notes.
2. Select **Approve workflows to run**. The required check `Validate PR title` does not start before that. A new push to the release PR needs a new approval.
3. Merge the release PR. The workflow creates the tag and the GitHub Release.

The [GitHub Releases](https://github.com/scottishwidow/scottishwidow-cloud-infrastructure/releases) hold the release notes. There is no `CHANGELOG.md`. Do not edit `.release-please-manifest.json` by hand. The release PR updates it.

### Correct a version before the release

If a merged PR has the wrong type or no `!`, add the correct commit message to the description of that PR:

```text
BEGIN_COMMIT_OVERRIDE
feat(honeynet)!: <subject> (#<PR number>)

BREAKING CHANGE: <operator step>
END_COMMIT_OVERRIDE
```

Then run the last `Release` workflow run again, or wait for the next push to `main`. The release PR shows the new version. Never write the marker `BEGIN_COMMIT_OVERRIDE` in a PR description for another purpose, because release-please reads the text after it as the commit message.

## Documentation

- [Architecture decision records](./docs/adr/)
