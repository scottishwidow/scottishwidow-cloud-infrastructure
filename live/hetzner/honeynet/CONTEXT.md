# Honeynet

The `honeynet` environment: hosts that invite attacks so that Suricata has real hostile traffic to inspect. It is hostile by design.

## Language

**Honeynet**:
The isolated set of hosts that attract and observe attacks. It has its own Hetzner project, network and SSH key. No other environment has a path into it. Its only path to another environment is the Sensor's write-only path to the Corpus.
_Avoid_: Lab, sandbox, DMZ

**Honeypot**:
A host with no public IP that runs emulated services to attract attacks. Nothing on it is trusted.
_Avoid_: Decoy, trap, target

**Persona**:
The host identity that every service on one Honeypot claims: hostname, OS, kernel and service versions. Each Honeypot has its own Persona. Every Persona is Ubuntu 22.04.
_Avoid_: Profile, disguise, cover

**Sensor**:
The single Honeynet host with public IPv4 addresses. Every packet between the internet and a Honeypot passes through it, and Suricata on it inspects them.
_Avoid_: Gateway, router, firewall, IDS box

**Honeypot Address**:
The public IPv4 on the Sensor that leads to one Honeypot. The Sensor forwards the honeypot ports on it to that Honeypot.
_Avoid_: Floating IP, decoy IP, lure address

**Log Volume**:
The Hetzner Volume that holds the Sensor logs and the EveBox database. It outlives the Sensor.
_Avoid_: Disk, data volume, log disk

**Containment**:
The rule that no new connection leaves a Honeypot for the internet. Replies to inbound connections are allowed.
_Avoid_: Data control, egress filtering, sandboxing

**Sinkhole**:
The fake internet service that answers a Honeypot's outbound HTTP, HTTPS, DNS, TFTP and FTP in place of the real destination. A connection to the Sinkhole never leaves the Honeynet, so Containment still holds.
_Avoid_: Fake internet, INetSim, egress proxy

**Session Evidence**:
The record of what an intruder typed, tried and downloaded on a Honeypot. Cowrie and OpenCanary write it.
_Avoid_: Transcript, capture, payload, session log

**Corpus**:
The retained telemetry from every Honeynet source. It is held outside the Honeynet hosts and outlives any of them. It is an S3 bucket in the Workloads account.
_Avoid_: Data lake, archive, log store, warehouse

**Hunt**:
A search for hostile activity that starts from a hypothesis and is written as SQL against the Corpus.
_Avoid_: Investigation, triage, analysis, threat hunt

**Hunt Host**:
The host that queries the Corpus. It is not a Honeynet host. It reads the Corpus through its instance profile, and it is destroyed with the Honeynet.
_Avoid_: Analysis box, jump host, workstation

**Address Registry**:
The reference dataset that maps an IP range to the AS number and the AS organisation that held it, and to the country where the range is located, on the date of one Registry Release. It is not part of the Corpus, because no Honeynet source produces it. The country is not the country where the AS is registered.
_Avoid_: GeoIP, threat intel, lookup table, enrichment data

**Registry Release**:
One monthly version of the Address Registry, named by its month. A Hunt reads one pinned Registry Release, so it sees the owner of an address on that month and not on the event date.
_Avoid_: Snapshot, update, version
