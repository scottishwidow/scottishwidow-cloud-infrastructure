# 36. Terraform shuts the Sensor down before the Log Volume moves

Date: 2027-01-02

## Status

Accepted. Replaces the separate volume attachment of
[ADR-0017](./0017-the-sensor-logs-live-on-a-volume-that-outlives-the-sensor.md).

## Context

ADR-0017 makes the attachment of the Log Volume a resource of its own. The
attachment depends on the server, so Terraform destroys it first when it replaces
the Sensor. Hetzner then detaches a mounted volume while Suricata, EveBox and
Vector write to it. One replacement left NUL bytes in `eve.json`, and records did
not reach the Corpus.

The provider can shut a server down before it deletes it. This alone does not
help, because the detach is still first.

## Decision

- **The volume holds `server_id`, and there is no attachment resource.** A new
  Sensor is an in-place update of the volume. Terraform deletes the old Sensor,
  creates the new one, then attaches the volume.
- **The Sensor has `shutdown_before_deletion = true`.** On the shutdown, systemd
  stops the three services, then unmounts the Log Volume.
- **The services stop in less time than the provider waits.** The provider waits
  about 30 seconds, then deletes the server with only a warning. Ansible limits the
  stop time of Suricata, EveBox, Vector and Squid. The default of Squid alone is
  30 seconds.
- **Vector keeps its saved position.** After a clean unmount, `eve.json` and the
  position agree.

## Rejected options

- **A workflow step that stops the services.** A direct `atmos terraform apply`
  does not run it, and it would stop the Sensor on each apply that does not replace
  it.
- **An Operator step in the README.** It depends on the Operator to remember it.
- **A safe restart position for Vector.** It helps only after a crash, and it can
  put duplicate records in the Corpus.

## Consequences

- The shutdown setting applies to a replacement only when it is already in the
  state. Terraform reads it from the state of the server that it deletes.
- The stop limits apply only after `configure` ran on the Sensor.
- Hetzner creates the volume in the location of the Sensor. The module has no
  `location` input.
- A crash, a power loss or a shutdown that takes too long can still damage the last
  records.
- The modules need Terraform 1.7 for the `removed` block.
