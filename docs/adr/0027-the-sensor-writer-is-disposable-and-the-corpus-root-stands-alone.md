# 27. The Sensor writer is disposable, and the `corpus` root stands alone

Date: 2026-12-11

## Status

Accepted. Narrows [ADR-0022](./0022-the-corpus-outlives-the-honeynet.md) and [ADR-0023](./0023-the-bootstrap-root-is-disposable-and-the-sensor-address-is-read-at-apply.md).

## Context

ADR-0022 makes `corpus` the durable root, and ADR-0023 makes `bootstrap` disposable.
But the `corpus` root also held the Sensor credential path: the Roles Anywhere trust
anchor, its profile and the writer role. At each plan it read:

- The Sensor primary IP from Hetzner, for the address condition in the writer role.
- The Sensor CA certificate from `pki/ca.crt`, for the trust anchor.

Both inputs are disposable. So the durable root could not plan, apply or destroy
without `bootstrap` and `pki/`. A Full teardown had to run in a fixed order. The
`pki/` directory and the local `bootstrap` state are in the working tree, and they
are lost when that directory is removed, for example a git worktree.

The credential path changes in each cycle anyway: ADR-0019 makes the CA new in each
cycle, and ADR-0023 makes the address new.

## Decision

The Sensor credential path moves to its own root, `sensor_writer`. It is disposable.
The `apply` workflow applies it after `corpus`. The `destroy` workflow destroys it
after `sensor` and before `bootstrap`.

The `corpus` root holds only the Corpus bucket and the Address Registry bucket. It
has no `hcloud` provider and reads no file outside its directory.

The `sensor_writer` root builds the Corpus bucket name from the same prefix, the
account ID and the region, as the `hunt` root does. It does not read the `corpus`
state.

The address condition and the common name condition do not change
([ADR-0019](./0019-the-sensor-holds-no-long-lived-aws-credential.md)).

## Considered Options

- **Drop the address condition.** Rejected. A stolen Sensor certificate and key
  would write to the Corpus from any address until the certificate expires. The
  `corpus` root would still read `pki/ca.crt`.
- **Move the `bootstrap` state to the state bucket and `pki/` out of the
  repository.** Rejected as the fix. It keeps the durable root dependent on
  disposable inputs, and the Full teardown order stays fixed.

## Consequences

- `corpus` can be planned, applied and destroyed when no Honeynet exists, with only
  `AWS_PROFILE`.
- The first apply after this change destroys the trust anchor, the profile and the
  writer role in `corpus`, and creates them again in `sensor_writer`. The trust
  anchor and profile ARNs change, so the `configure` workflow must run again before
  the Sensor ships again.
- The `sensor_writer` root still needs `bootstrap` and `pki/` at plan. It is
  disposable, so this matches its life cycle.
- The `corpus_bucket_prefix` value is in two roots, as it already is in `hunt`.
- `pki/` and the local `bootstrap` state can still be lost with the working tree.
  A loss now affects only the current cycle.
