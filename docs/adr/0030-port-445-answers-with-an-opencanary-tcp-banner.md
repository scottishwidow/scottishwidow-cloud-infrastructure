# 30. Port 445 answers with an OpenCanary TCP banner

Date: 2026-12-19

## Status

Accepted

## Context

[ADR-0015](./0015-opencanary-replaces-dionaea-and-port-445-becomes-a-dark-port.md)
made port 445 a Dark Port. The Sensor forwards it, and no service answers it.

The Corpus showed what Suricata gets from a Dark Port. On port 445, every flow
had the state `new`, only SYN packets, and no packet to the client. EVE had no
`smb` event, and no SMB rule fired. The only alerts were reputation rules that
read the packet header. On ports 1433 and 3306, where OpenCanary completes the
handshake, ET Open rules for those protocols fired.

In SMB, the client speaks first. When the TCP handshake completes, the client
sends its Negotiate Request, and Suricata can parse it as SMB.

Four options were examined:

- **Keep the Dark Port.** Suricata gets no SMB traffic.
- **Real Samba.** A real file-sharing service on a contained host is a larger
  escape surface than the Dionaea that ADR-0015 removed.
- **Beelzebub.** Its `tcp-445-smb` lure answers with a banner and canned
  replies. It adds a third Docker Compose project, a third set of role defaults
  and a third log format.
- **The OpenCanary `tcpbanner` module.** It answers with a banner and canned
  replies, in the OpenCanary project that already runs on the Honeypot.

## Decision

- **OpenCanary `tcpbanner` answers port 445.** One instance listens on an
  unprivileged port in the container. It sends no banner on connect, because a
  real SMB server never speaks first. It answers each received data chunk with a
  short text reply.
- **Docker publishes 445, not the Sensor.** The Sensor forwards 445 unchanged.
  Suricata inspects packets after the Sensor DNAT, so a Sensor redirect would
  show SMB to Suricata on the mapped port, and ET Open SMB rules that name port
  445 would not fire. The Compose project publishes host port 445 to the
  container port. The container still binds no privileged port.
- **Default logging mode.** `alertstring` and keepalive stay off. OpenCanary
  logs a connection record for each connection, and no client data. Suricata
  keeps the payload, as ADR-0015 says.
- **Port 445 makes no Persona claim.** A text reply cannot express an SMB
  dialect, so it cannot claim the Samba version of the
  [Persona](./0025-every-honeypot-service-claims-one-ubuntu-persona.md).

## Consequences

- Port 445 reads as `open` to a scanner, not `filtered`.
- `tcpbanner` sends UTF-8 text only. It cannot send an SMB2 Negotiate Response,
  which starts with the byte `0xFE`. The client rejects the reply and stops after
  its Negotiate Request. Rules for later SMB stages, such as Session Setup, do
  not fire.
- OpenCanary logs the container port as `dst_port`, not 445. The Hunt views join
  Session Evidence to flows on the source address and port, so the join is not
  affected.
- OpenCanary 0.9.10 has no idle timeout and no connection limit for
  `tcpbanner`, and the module never closes a connection. The container has
  memory and PID limits until a release adds these settings.
- No Dark Port remains, so the term leaves the glossary.
- The Sensor is not replaced, because the honeypot ports and the DNAT do not
  change.
