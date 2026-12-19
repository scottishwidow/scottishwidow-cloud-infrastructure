# 28. Host user data owns the host network

Date: 2026-12-19

## Status

Accepted

## Context

The Sensor needs IPv4 forwarding and a complete nftables rule set: input filter,
forward filter with Containment, and DNAT of the honeypot ports. Each Honeypot
needs its own nftables rule set. Two tools can configure a host: cloud-init user
data from Terraform, and Ansible. If both tools write the same files, each run
can undo the other.

The rule sets change almost never, and they enforce Containment. A user data
change replaces the host, but the Sensor address outlives the server
([ADR-0029](./0029-the-sensor-public-ipv4-outlives-the-sensor-server.md)), so a
replacement costs nothing extra.

## Decision

- The user data of each host owns sysctl and the complete, static nftables rule
  set:
  - `live/hetzner/honeynet/sensor/cloud-init.yaml.tftpl` for the Sensor.
  - `live/hetzner/honeynet/honeypots/cloud-init.yaml.tftpl` for the Honeypots.
- Ansible never writes nftables or sysctl. It only reads them, and it stops if a
  rule that the user data owns is missing. The `sensor_network_check` role does
  this on the Sensor.
- Software that Ansible installs on a host must not write the host packet filter.

## Consequences

- Each host has its packet filter at boot, with no Ansible run. Containment does
  not wait for Ansible.
- A new firewall rule goes in the template and replaces the host. After the
  replacement, run `atmos workflow configure -f honeynet` again.
- A tool that writes the packet filter, such as rootful Docker, cannot run on a
  Honeynet host.
