# 16. The Sinkhole runs in rootless Podman on the Sensor, behind a static DNAT

Date: 2026-10-16

## Status

Accepted

## Context

Containment drops every new outbound connection from a Honeypot. When an
attacker in a Cowrie session runs `wget`, the download fails and the attack
chain stops. Suricata then sees only the first packets of the download.

ADR-0013 says to add a sinkhole in a separate change and not to open
Containment. It also says that the attacker cannot reach the Sensor. A sinkhole
is a service that talks to traffic the attacker controls, so it changes that
statement.

The Honeypots have no resolver. With no server set, the Docker DNS forwards to
the host stub resolver, so a Cowrie lookup fails. Loaders often use a literal
IP in the URL.

## Decision

- **CoreDNS and nginx are the Sinkhole.** CoreDNS answers every `A` query with
  `1.1.1.1` and every `AAAA` query with no answer. nginx
  answers every path and method on HTTP and HTTPS with `200`, one fixed body
  that holds the marker `honeynet-sinkhole`, and `application/octet-stream`.
- **The Sinkhole runs on the Sensor in rootless Podman**, with Quadlet units
  and pasta networking. Each container has its own user and network
  namespace. The containers publish high ports on the Sensor private IP.
- **A static DNAT in the Sensor user data** sends new connections from the
  Honeynet network to an address outside it on `tcp 80`, `tcp 443` and
  `udp/tcp 53` to the Sinkhole ports on `10.20.0.2`. The `input` chain accepts
  those ports from the Honeynet network only.
- **The `input` chain queues the Sinkhole flows**:
  `ip saddr $honeynet ct status dnat queue num 0 bypass`, before the
  established rule, as in the `forward` chain (ADR-0014).
- **Ansible generates one self-signed certificate** for nginx and keeps it
  across runs.
- **The Docker daemon on the Honeypots uses `8.8.8.8` as its DNS server.** The
  address is outside the Honeynet, so the DNAT sends the queries to CoreDNS.
- **Only HTTP, HTTPS and DNS go to the Sinkhole.** TFTP and FTP are a separate
  change.

INetSim is not used. Its last release is from 2020, and ADR-0015 removed
Dionaea for the same reason. CoreDNS and nginx are maintained and have official
images.

Rootful Docker is not used. It writes iptables rules and sets the iptables
`FORWARD` policy to `drop`, which can drop the forwarded honeypot flows. The
Sensor's `flush ruleset` also removes its rules. This contradicts ADR-0028.
Rootless Podman writes no packet filter rules.

Host packages without containers are not used, because they give the Sinkhole no
separate network namespace.

The DNS answer is outside the Honeynet, so a hostname and a literal IP take the
same DNAT path.

The DNS answer is a globally routable address, not TEST-NET-2
(`198.51.100.0/24`). Cowrie `wget` refuses an address that Python
`ipaddress` does not mark `is_global`, and the documentation ranges are not
global. No traffic to the answer leaves the Honeynet: the DNAT sends `tcp 80`
and `tcp 443` to the Sinkhole, and Containment drops all other ports.

## Consequences

- ADR-0013 still applies, with a narrower statement: the attacker cannot reach
  the host namespaces of the Sensor. The attacker can reach the Sinkhole
  containers on the Sensor, as they can reach the allowlist proxy.
- Containment does not change. A DNAT'd connection goes to the `input` chain
  and never leaves the Honeynet. The Containment counter does not count it.
- When the Sinkhole is stopped, the DNAT stays and the Sensor refuses the
  connection. Nothing leaves the Honeynet. There is no variable to turn the
  Sinkhole off.
- Suricata sees the Sinkhole flows in IDS mode through af-packet, and in IPS
  mode through the `input` queue rule. They fail open in the same way as the
  forwarded flows.
- Cowrie stores the Sinkhole body as the downloaded file. Its SHA-256 belongs
  to the Sinkhole, not to the attacker's payload. The Honeynet still collects
  no malware samples.
- A change to the DNAT or the `input` rules replaces the Sensor. After the
  replacement, run `make configure` again.

## Amendment, 2026-11-20

Atmos workflows replace the Makefile. `make configure` is now `atmos workflow configure -f honeynet`.

## Amendment, 2027-01-02

TFTP (`udp/69`) and passive FTP (`tcp/21`) also go to the Sinkhole.

- **One custom responder answers both protocols.** It uses only the Python
  standard library and runs in the official Python image, in its own rootless
  container on the Sensor. Each read request gets the response body of the
  Sinkhole. The responder refuses TFTP writes, FTP uploads and active-mode FTP,
  and it writes nothing to disk.
- **TFTP replies come from the port that received the request.** RFC 1350 lets
  the server choose a new port for each transfer. A reply from a new port does
  not match the connection that the Sensor redirected, so it does not get
  through the NAT. The responder keeps no state for a transfer: the
  client does the retransmission.
- **FTP data uses one fixed port**, `sinkhole_ports.ftp_data`. A client connects
  to the original destination address on the port that the `PASV` reply names, so
  the Sensor redirects that same port. The `PASV` reply names `1.1.1.1`, for the
  clients that use the address in the reply. Each data connection gets the
  response body at once, without a link to a control connection, so an idle
  client cannot hold the port.

## Amendment, 2027-01-02: Suricata sees the Sinkhole replies in IPS mode

The Sinkhole runs on the Sensor, so its replies leave through the `output`
chain. The `input` queue rule gives Suricata only the requests. A TCP flow with
one direction gets no `http`, `tls` or `ftp` event.

- **The `output` chain queues the Sinkhole replies**:
  `ip daddr $honeynet ct status dnat queue num 0 bypass`. The Sinkhole still
  answers when nothing reads the queue (ADR-0014).
- **The Sinkhole DNS port is a DNS detection port of Suricata**, for UDP and
  TCP. In IPS mode, Suricata sees the flow after the DNAT, on that port. Port 53
  stays a detection port, because IDS mode sees the flow before the DNAT.
- A change to the `output` rules also replaces the Sensor.

## Amendment, 2027-01-02: Cowrie fetches do not verify certificates

The Sinkhole certificate is self-signed and names no host, so Cowrie refused it
and each HTTPS fetch in a session failed.

- **Cowrie fetches accept any certificate.** A startup file in the Cowrie
  container replaces the TLS policy that the fetch commands use. The Cowrie
  output plugins still verify certificates. Containment does not change, so a
  fetch can reach only the Sinkhole.
- **A Sinkhole CA that signs a certificate for each name is rejected.** A client
  sends no server name for a literal IP, and the DNAT hides the original address
  from the Sinkhole. The Sinkhole then cannot know which address to sign for, and
  loaders often use a literal IP.
- **The startup file depends on Cowrie internals.** It replaces
  `BrowserLikePolicyForHTTPS` in `cowrie.core.download`. Python continues when
  the startup file fails, so a Cowrie update can break HTTPS fetches with no
  other sign. The live tests of the Cowrie downloads find this.
