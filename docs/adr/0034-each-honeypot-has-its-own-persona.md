# 34. Each Honeypot has its own Persona

Date: 2027-01-01

## Status

Accepted. Replaces [ADR-0025](./0025-every-honeypot-service-claims-one-ubuntu-persona.md).

## Context

ADR-0025 gave one Persona to every Honeypot service, so that the banners on one
host agree. The Honeynet then had one Honeypot.

[ADR-0035](./0035-honeypot-addresses-are-floating-ips-on-the-one-sensor.md) adds
Honeypots on more addresses. Two addresses that show the same hostname, users
and hardware look like one host or like copies of one image. An attacker who
finds the first Honeypot then also knows the second.

## Decision

- **One Persona for each Honeypot.** A Persona has its own hostname, admin user,
  password hashes, accepted root passwords, CPU and memory values. They are in
  `honeypot_identity` in `playbooks/host_vars/<Honeypot>.yml`.
- **Every Persona is Ubuntu 22.04.** The OS name, the kernel and the service
  versions are in one place, `honeypot_release` in `group_vars/all.yml`. They
  are the versions that ADR-0025 selected.
- **`honeypot_persona` joins the two.** The roles read only this variable. No
  role holds its own banner.
- **Cowrie generates the SSH host keys** on each Honeypot at its first start. No
  key is in the repository.
- **These decisions of ADR-0025 stay:** the MariaDB banner, the Cowrie file
  contents from templates, the list of weak root passwords, the OpenCanary HTTP
  skin and the Sinkhole body.

## Consequences

- A new Honeypot needs a file in `host_vars`. Without it, `site.yml` fails.
- `verify` fails when two Honeypots show the same SSH host key or the same
  hostname.
- The service versions, the HTTP sign-in page and the Cowrie directory tree are
  the same on every Honeypot. An attacker can still use them to link the
  Honeypots.
- The tells that ADR-0025 lists stay.
