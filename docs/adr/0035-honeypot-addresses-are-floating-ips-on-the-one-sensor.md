# 35. Honeypot Addresses are Floating IPs on the one Sensor

Date: 2027-01-01

## Status

Accepted

## Context

The Honeynet had one public address, one Honeypot and one Persona. The sample is
small, and one fingerprint of Cowrie identifies all of it.

A Hetzner server has at most one primary IPv4. The writer role permits writes to
the Corpus only from the Sensor primary IPv4
([ADR-0019](./0019-the-sensor-holds-no-long-lived-aws-credential.md)).

The cost limit for more Honeypots is EUR 10 a month.

## Decision

- **One Honeypot Address for each Honeypot.** The Sensor forwards the same
  honeypot ports on each address to the Honeypot of that address.
- **`honeypot-1` keeps the Sensor primary IPv4.** The writer role does not
  change. The Sensor starts its own connections from this address.
- **Each further Honeypot gets a Floating IPv4** in the Sensor location,
  assigned to the Sensor. The Sensor configures the address on its public
  interface.
- **The lifecycle is that of the Sensor primary IPv4**
  ([ADR-0029](./0029-the-sensor-public-ipv4-outlives-the-sensor-server.md)). The
  Floating IPv4 is in the `bootstrap` root with delete protection. It stays when
  Terraform replaces the Sensor, and a Teardown destroys it
  ([ADR-0023](./0023-the-bootstrap-root-is-disposable-and-the-sensor-address-is-read-at-apply.md)).
- **The forward rules do not match traffic from the Honeynet.** A Honeypot
  cannot reach another Honeypot through its Honeypot Address.
- **The Honeynet starts with two Honeypots.** The Hetzner price list of
  2027-01-01 gives, without VAT, USD 3.50 a month for a Floating IPv4 and
  USD 6.49 a month for a `cx23` in `fsn1`. The second Honeypot adds USD 9.99 a
  month.

## Rejected options

- **More Sensors in other locations.** Each Sensor needs its own server, Log
  Volume and Corpus credential. This stays possible later.
- **Addresses in other ASNs.** The hostile hosts stay on Hetzner
  ([ADR-0026](./0026-the-hostile-hosts-run-on-hetzner-and-the-retained-data-on-aws.md)).
- **One Persona for all Honeypots.** See
  [ADR-0034](./0034-each-honeypot-has-its-own-persona.md).
- **One Honeypot on many addresses.** Every address would show the same SSH host
  keys, so an attacker could link the addresses.

## Consequences

- A change to the number of Honeypots changes the Sensor user data, so Terraform
  replaces the Sensor.
- The Honeypots share one private network. Traffic between two Honeypots does not
  pass the Sensor, so Containment cannot stop it and Suricata does not see it. The
  nftables rules of each Honeypot drop all traffic from the Honeynet range, except
  from the Sensor.
- All Honeypot Addresses are in the Hetzner ASN and in one location.
- One Sensor carries the traffic of every Honeypot. When it stops, every
  Honeypot is offline.
- A third Honeypot goes above the cost limit.
- Suricata records name the private IP of the Honeypot, not its Honeypot
  Address.
- A Floating IPv4 costs money while no server has it.
