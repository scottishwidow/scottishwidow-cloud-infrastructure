# 26. The hostile hosts run on Hetzner, and the retained data on AWS

Date: 2026-12-11

## Status

Accepted. Records the reasons behind [ADR-0013](./0013-suricata-runs-on-an-inline-sensor-that-enforces-containment.md) and [ADR-0018](./0018-the-corpus-is-an-s3-bucket-in-the-shared-aws-account.md) in one place.

## Context

The Honeynet uses two providers. The Sensor and the Honeypots are on Hetzner. The
Corpus, the Address Registry, the Sensor writer role and the Hunt Host are on AWS.

ADR-0013 and ADR-0018 give part of the reason for each side. No record gives the
reason for the split as a whole. Without it, a later change could move a hostile
host to AWS, or the Corpus to Hetzner, and lose a property that the split gives.

## Decision

Hosts that attackers reach run on Hetzner. Data that outlives the Honeynet, and the
host that reads it, run on AWS.

Reasons for Hetzner for the hostile hosts:

- The hostile hosts share no network, credential or account with AWS. The only path
  from the Honeynet to AWS is the Sensor write path
  ([ADR-0019](./0019-the-sensor-holds-no-long-lived-aws-credential.md)).
- The inline Sensor enforces Containment
  ([ADR-0013](./0013-suricata-runs-on-an-inline-sensor-that-enforces-containment.md)).
  AWS Traffic Mirroring copies packets and cannot drop them, so it cannot enforce
  Containment.
- A Hetzner server price includes a traffic allowance. Hostile traffic does not
  change the cost.
- An abuse report about a Honeypot goes to Hetzner. It can lock the Honeynet Hetzner
  project. It cannot lock the AWS account that also holds Nextcloud and the
  Terraform state buckets.

Reasons for AWS for the retained data:

- S3 costs less than Hetzner Object Storage for the Corpus volume, and S3 has a
  Terraform resource. Hetzner Object Storage has none
  ([ADR-0018](./0018-the-corpus-is-an-s3-bucket-in-the-shared-aws-account.md)).
- IAM Roles Anywhere gives the Sensor a short-lived, write-only credential with no
  long-lived secret on the Sensor
  ([ADR-0019](./0019-the-sensor-holds-no-long-lived-aws-credential.md)).
- The Hunt Host is in the same region as the Corpus. A read from S3 in the same
  region has no data transfer charge.

## Considered Options

- **All on AWS.** Rejected. Containment needs an inline host that AWS Traffic
  Mirroring cannot give, hostile traffic adds egress cost, and an abuse report can
  lock the shared account.
- **All on Hetzner.** Rejected. Hetzner Object Storage has no Terraform resource and
  costs more for this volume, and the Sensor would need a long-lived S3 key.

## Consequences

- The Sensor sends telemetry across the internet to S3. The Sensor write path is
  the only connection between the two providers.
- A provisioning needs a Hetzner token and an AWS profile.
- The `sensor_writer` root reads a Hetzner resource to build an AWS policy. See
  [ADR-0027](./0027-the-sensor-writer-is-disposable-and-the-corpus-root-stands-alone.md).
- The cost model has two parts: a flat Hetzner cost while the Honeynet runs, and an
  S3 storage cost for 13 months of Corpus objects.
