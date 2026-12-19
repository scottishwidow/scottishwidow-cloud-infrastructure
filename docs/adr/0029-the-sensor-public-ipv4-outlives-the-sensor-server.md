# 29. The Sensor public IPv4 outlives the Sensor server

Date: 2026-12-19

## Status

Accepted

## Context

The Sensor public IPv4 is the address of the Honeynet, and the writer role
permits writes to the Corpus only from it
([ADR-0019](./0019-the-sensor-holds-no-long-lived-aws-credential.md)). Hetzner
replaces a server when its image or type changes, and the IP that comes with the
server goes away with it. Each Sensor replacement would then change the address.

## Decision

The Sensor public IPv4 is a separate `hcloud_primary_ip` with
`auto_delete = false` and `delete_protection = true`, in the `bootstrap` root. It
is assigned to the Sensor server. The server does not get the IP that Hetzner
creates with it. There is no public IPv6.

## Consequences

- Terraform can replace the Sensor server, and the IP stays the same.
- The `bootstrap` root is disposable
  ([ADR-0023](./0023-the-bootstrap-root-is-disposable-and-the-sensor-address-is-read-at-apply.md)),
  so the IP does not outlive a Teardown.
- To delete the IP, first set `delete_protection = false` and apply.
- The IP costs money while no server has it.
