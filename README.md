# scottishwidow-infrastructure

## Environments

Each environment has one Atmos stack.

| Environment | Path | Stack | Documentation |
| --- | --- | --- | --- |
| Organization | `live/aws/organization` | `aws-organization` | [Organization](./live/aws/organization/README.md) |
| Management | `live/aws/management` | `aws-management` | [Management](./live/aws/management/README.md) |
| Honeynet | `live/hetzner/honeynet`, `live/aws/honeynet` | `honeynet` | [Honeynet](./live/hetzner/honeynet/README.md) |

For the terms and the relations between the environments, see [CONTEXT-MAP.md](./CONTEXT-MAP.md).

## Prerequisites

### Tools

- Terraform 1.10 or later, and earlier than 2.0. The S3 backends use `use_lockfile`, which needs 1.10. The exact constraint of each root is `required_version` in its `versions.tf`.
- Atmos, at the exact version in `version.constraint.require` of `atmos.yaml`. Atmos stops on another version.
- Ansible, to configure the hosts.
- uv, to run the pytest checks of the Honeynet.
- OpenSSL 3, for the Sensor CA of the Honeynet.

### AWS credentials

The Terraform roots keep their state in S3 buckets in `eu-central-1`:

| Roots | State bucket |
| --- | --- |
| `live/aws/organization`, `live/aws/organization/identity-center` | `tf-state-scottishwidow-management`, keys under `organization/` |
| `live/aws/management/*` | `tf-state-scottishwidow-management`, keys under `mgmt/` |
| `live/hetzner/honeynet/*`, `live/aws/honeynet/*` | `tf-state-scottishwidow-hetzner`, keys under `honeynet/` |

The Hetzner `bootstrap` roots keep their state locally.

The credentials must be able to read, write and delete objects in the bucket, including the `.tflock` lock file.

```sh
export AWS_PROFILE=<profile>
```

### Hetzner Cloud tokens

The Honeynet has its own Hetzner Cloud project and API token with Read & Write permission:

```sh
export HONEYNET_HCLOUD_TOKEN=<token>
```

The `honeynet` stack gives the token to Terraform as `HCLOUD_TOKEN`, in the `env:` section of the stack file. Atmos ignores an `HCLOUD_TOKEN` that the shell already exports.

### Bootstrap a new state bucket

A bootstrap root can keep its state in the bucket that it creates. When the bucket does not exist yet, do these steps in this sequence:

1. In the bootstrap root, set the bucket and key in the `backend "s3"` block.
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

### Hetzner bootstrap

`live/hetzner/bootstrap` creates the Hetzner state bucket. Apply it before all other Hetzner roots:

```sh
cd live/hetzner/bootstrap
terraform apply
```

## Atmos

The workflows in `stacks/workflows/` own the apply and destroy order of each environment. Run Atmos from the repository root:

```sh
atmos workflow <workflow> -f <stack>
```

These rules apply to all stacks:

- `apply` and `destroy` ask for confirmation at each root.
- `apply` ends after the last Terraform root. Run `configure` and `verify` separately.
- There is no `plan` workflow. A root reads earlier roots with data sources, so its plan does not show changes that are not yet applied to those roots. Plan one root at a time:

  ```sh
  atmos terraform plan <component> -s <stack>
  ```

- No workflow turns off delete protection. Turn off the protection and apply that root before a `destroy` workflow. A protected resource stops the destroy at its root.
- Stack files are the only source of Terraform variable values. Only secrets come from `TF_VAR_*` or the environment.

The state bucket `bootstrap` roots, `live/aws/management/bootstrap` and `live/hetzner/bootstrap`, have no stack entry. Run them with plain Terraform, as in [Bootstrap a new state bucket](#bootstrap-a-new-state-bucket).

## Releases

The repository has one version. The [`Release` workflow](./.github/workflows/release-please.yml) runs release-please on each push to `main`. It keeps one release PR open with the next version. The title rules are in the Git section of [AGENTS.md](./AGENTS.md#git).

| PR title | Next version |
| --- | --- |
| Any type with `!`, for a [Breaking change](./CONTEXT-MAP.md#shared-language) | Major |
| `feat` | Minor |
| `fix`, `perf`, `revert` | Patch |
| `refactor`, `docs`, `ci`, `test`, `chore` | No release |

The largest change since the last release sets the version.

### Publish a release

1. Open the release PR, `chore(main): release <version>`, and examine the version and the notes.
2. Select **Approve workflows to run**. The required check `Validate PR title` does not start before that. A new push to the release PR needs a new approval.
3. Merge the release PR. The workflow creates the tag and the GitHub Release.

Do not edit `.release-please-manifest.json` by hand. The release PR updates it.

### Correct a version before the release

If a merged PR has the wrong type or no `!`, add the correct commit message to the description of that PR:

```text
BEGIN_COMMIT_OVERRIDE
feat(honeynet)!: <subject> (#<PR number>)

BREAKING CHANGE: <operator step>
END_COMMIT_OVERRIDE
```

Then run the last `Release` workflow run again, or wait for the next push to `main`. The release PR shows the new version. Never write the marker `BEGIN_COMMIT_OVERRIDE` in a PR description for another purpose, because release-please reads the text after it as the commit message.
