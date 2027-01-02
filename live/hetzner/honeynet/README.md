# Honeynet

The Honeynet attracts real attacks so that Suricata can inspect hostile traffic. It is hostile by design. It shares no network, Hetzner project, token or SSH key with other environments. For the terms, see [CONTEXT.md](./CONTEXT.md).

## Architecture

```mermaid
flowchart LR
    attacker(["Internet<br/>attackers"])
    operator(["Operator<br/>workstation"])

    subgraph hcloud["Hetzner Cloud project: honeynet"]
        fw["Hetzner firewall<br/>tcp 21, 22, 23, 80, 445, 1433, 3306 from any<br/>tcp 2222 from admin_cidrs"]

        subgraph net["Network honeynet 10.20.0.0/24<br/>route 0.0.0.0/0 via 10.20.0.2"]
            hgw["Hetzner network gateway<br/>10.20.0.1"]

            subgraph sensor["Sensor<br/>one Honeypot Address for each Honeypot + 10.20.0.2"]
                direction TB
                sshd_s["sshd :2222<br/>key only"]
                subgraph nft["nftables (user data)"]
                    dnat["prerouting DNAT<br/>each Honeypot Address to its Honeypot<br/>Honeypot 80/443/53/69/21 and FTP data<br/>out to Sinkhole"]
                    fwd["forward chain<br/>1. Containment drop<br/>2. queue 0 bypass<br/>3. established accept"]
                    inp["input chain<br/>queue 0 bypass for Sinkhole flows<br/>proxy, collector, NTP and Sinkhole ports<br/>from Honeynet only"]
                    outp["output chain<br/>queue 0 bypass for Sinkhole replies"]
                end
                suricata["Suricata<br/>IDS: af-packet / IPS: NFQUEUE 0<br/>ET Open + local rules"]
                evebox["EveBox<br/>127.0.0.1:5636"]
                logvol[("Log Volume<br/>/srv/honeynet")]
                squid["Squid allowlist proxy<br/>10.20.0.2:3128"]
                vector_s["Vector<br/>collector :6000<br/>disk buffers"]
                signer["aws_signing_helper<br/>Sensor certificate"]
                chrony["chrony<br/>NTP udp 123"]
                subgraph sink["Sinkhole (rootless Podman)"]
                    nginx["nginx<br/>:10080 HTTP, :10443 HTTPS<br/>200 + empty shell script"]
                    coredns["CoreDNS<br/>:10053<br/>A = 1.1.1.1, AAAA empty"]
                    transfer["Python responder<br/>:10069 TFTP, :10021 FTP, :10020 FTP data<br/>empty shell script"]
                end
            end

            subgraph hp["Each Honeypot: honeypot-1 10.20.0.11, honeypot-2 10.20.0.12<br/>no public IP"]
                direction TB
                cowrie["Cowrie<br/>SSH :2222, Telnet :2223"]
                canary["OpenCanary<br/>FTP :2121, HTTP :8080<br/>MSSQL :1433, MySQL :3306<br/>TCP banner :445→4445"]
                sshd_h["sshd :22<br/>from 10.20.0.2 only"]
                dockerd["Docker daemon<br/>DNS 8.8.8.8, proxy :3128"]
                ttyexport["TTY log exporter<br/>no network access"]
                vector_h["Vector<br/>disk buffer"]
                timesyncd["timesyncd<br/>Sensor only"]
            end
        end
    end

    subgraph aws["AWS: Workloads account"]
        rolesanywhere["IAM Roles Anywhere<br/>trust anchor = Sensor CA<br/>writer role"]
        corpus[("Corpus bucket<br/>source= / host= / dt=")]
        hunt["Hunt Host<br/>DuckDB, hunt command, JupyterLab<br/>no inbound ports"]
    end

    upstream["Allowlisted mirrors<br/>Ubuntu, Hetzner, Docker"]

    attacker -->|"tcp 21, 22, 23, 80,<br/>445, 1433, 3306"| fw
    operator -->|"SSH :2222"| fw
    fw --> dnat
    dnat --> fwd
    fwd -->|"22→2222, 23→2223"| cowrie
    fwd -->|"21→2121, 80→8080,<br/>445, 1433, 3306"| canary
    fwd -. "NFQUEUE 0 / af-packet" .-> suricata
    inp -. "NFQUEUE 0 / af-packet" .-> suricata
    outp -. "NFQUEUE 0 / af-packet" .-> suricata
    suricata -->|"eve.json"| evebox
    suricata -->|"EVE, PCAP"| logvol
    evebox -->|"database"| logvol
    fw --> sshd_s
    sshd_s -. "ProxyCommand SSH :22" .-> sshd_h

    hp -->|"default route"| hgw
    hgw -->|"network route"| sensor
    cowrie -->|"wget, tftp, ftpget,<br/>DNS lookups"| dnat
    dnat --> inp
    inp --> nginx
    inp --> coredns
    inp --> transfer
    sink -->|"replies"| outp
    dockerd -->|"apt, image pulls"| squid
    squid --> upstream
    fwd -->|"any other new<br/>outbound: DROP"| blocked(["Dropped<br/>Containment"])

    cowrie -->|"cowrie.json"| vector_h
    cowrie -->|"TTY logs"| ttyexport
    ttyexport -->|"frame records"| vector_h
    canary -->|"opencanary.log"| vector_h
    vector_h -->|"Session Evidence<br/>tcp 6000"| inp
    inp --> vector_s
    timesyncd -->|"udp 123"| inp
    inp --> chrony
    logvol -->|"eve.json"| vector_s
    vector_s -. "credential process" .-> signer
    signer -->|"HTTPS 443"| rolesanywhere
    vector_s -->|"HTTPS 443<br/>gzip NDJSON"| corpus
    hunt -->|"HTTPS 443<br/>read only"| corpus
    operator -->|"SSM session"| hunt
```

## Hosts

| Host | Address | Runs |
| --- | --- | --- |
| Sensor | The Honeypot Addresses, `10.20.0.2` | nftables, Suricata, EveBox, Squid, Sinkhole (nginx, CoreDNS, Python responder), Vector, `aws_signing_helper`, chrony |
| `honeypot-1`, `honeypot-2` | `10.20.0.11`, `10.20.0.12`, no public IP | Cowrie and OpenCanary in Docker, the TTY log exporter, Vector, timesyncd |
| Hunt Host | AWS VPC public subnet, no inbound ports | DuckDB, the `hunt` command, JupyterLab on `127.0.0.1` |

The Log Volume is attached to the Sensor at `/srv/honeynet`. It holds `/var/log/suricata`, `/var/lib/evebox` and `/var/lib/vector`, and it stays when Terraform replaces the Sensor.

The Honeypot Address of `honeypot-1` is the Sensor primary IPv4. The Honeypot Address of each further Honeypot is a Floating IPv4. The Sensor starts its own connections from the primary IPv4.

Every packet between the internet and a Honeypot goes through the Sensor. The Honeypot default route goes to the Hetzner network gateway. The network route sends it to the Sensor.

## Traffic

| Flow | Path | Result |
| --- | --- | --- |
| Attack on a honeypot port | Sensor DNAT, then forward chain | Cowrie or OpenCanary answers. |
| New Honeypot connection to the internet | Forward chain, rule 1 | Dropped (Containment). |
| Honeypot to another Honeypot | Private network, not through the Sensor | Dropped by the nftables rules of the other Honeypot. |
| Honeypot HTTP, HTTPS, DNS, TFTP or passive FTP to the internet | Sensor DNAT to the Sinkhole | The Sinkhole answers. Nothing leaves the Honeynet. |
| Honeypot apt and image pulls | Squid on `10.20.0.2:3128` | Allowlisted domains only. |
| Operator SSH | Sensor `:2222`, then ProxyCommand to Honeypot `:22` | Key only, from `admin_cidrs`. |
| Session Evidence | Honeypot Vector to Sensor Vector on `10.20.0.2:6000` | The Sensor forwards records from known sources and hosts only. |
| Telemetry to the Corpus | Sensor Vector to S3 over HTTPS, with Roles Anywhere credentials | Gzip objects under `source=/host=/dt=`. The [`corpus` lifecycle rule](../../aws/workloads/honeynet/corpus/README.md#resources) expires them. |
| Honeypot time | timesyncd to chrony on Sensor `udp 123` | The Honeypot ignores time servers from DHCP. |
| Hunt | Operator SSM session to the Hunt Host. DuckDB reads the Corpus over HTTPS. | Read only. The Hunt Host accepts no inbound connections. |

Suricata sees both directions of all forwarded and Sinkhole flows. In IPS mode, the forward chain queues the forwarded flows, the input chain queues the requests to the Sinkhole, and the output chain queues the Sinkhole replies. `bypass` makes the Sensor fail open when Suricata does not read the queue. Containment does not depend on Suricata.

## Ports

The ports are the same on every Honeypot Address.

| Public port | Honeypot port | Service |
| --- | --- | --- |
| 22 | 2222 | Cowrie SSH |
| 23 | 2223 | Cowrie Telnet |
| 21 | 2121 | OpenCanary FTP |
| 80 | 8080 | OpenCanary HTTP |
| 1433 | 1433 | OpenCanary MSSQL |
| 3306 | 3306 | OpenCanary MySQL |
| 445 | 445 | OpenCanary TCP banner. Docker publishes it to 4445 in the container. |

## Terraform roots

Each root keeps its state in `tf-state-scottishwidow-workloads`. The AWS roots are in the `aws-workloads` stack, and the other roots are in the `hetzner-honeynet` stack.

| Root | Stack component | State key | Owns |
| --- | --- | --- | --- |
| `bootstrap/` | `hetzner/honeynet/bootstrap` | `hetzner/honeynet/bootstrap/terraform.tfstate` | The Hetzner SSH key and the Honeypot Addresses |
| [`live/aws/workloads/honeynet/corpus/`](../../aws/workloads/honeynet/corpus/README.md) | `aws/workloads/honeynet/corpus` | `aws/workloads/honeynet/corpus/terraform.tfstate` | The Corpus bucket and the Address Registry bucket |
| [`live/aws/workloads/honeynet/sensor_writer/`](../../aws/workloads/honeynet/sensor_writer/README.md) | `aws/workloads/honeynet/sensor_writer` | `aws/workloads/honeynet/sensor_writer/terraform.tfstate` | The Sensor writer role and the Roles Anywhere trust anchor |
| `network/` | `hetzner/honeynet/network` | `hetzner/honeynet/network/terraform.tfstate` | The network `10.20.0.0/24` and its route to the Sensor |
| `sensor/` | `hetzner/honeynet/sensor` | `hetzner/honeynet/sensor/terraform.tfstate` | The Sensor, its firewall and the Log Volume |
| `honeypots/` | `hetzner/honeynet/honeypots` | `hetzner/honeynet/honeypots/terraform.tfstate` | The Honeypots |
| [`live/aws/workloads/honeynet/hunt/`](../../aws/workloads/honeynet/hunt/README.md) | `aws/workloads/honeynet/hunt` | `aws/workloads/honeynet/hunt/terraform.tfstate` | The Hunt Host, its VPC and its scratch bucket |

## Workflows

The workflows are in `stacks/workflows/honeynet.yaml`. All workflows need `AWS_PROFILE`, a profile of the Workloads account, and `AWS_WORKLOADS_ACCOUNT_ID`. All workflows except `apply-hunt`, `configure-hunt`, `verify-hunt`, `hunt-notebook`, `refresh-address-registry` and `destroy-corpus` also need `HONEYNET_HCLOUD_TOKEN`.

| Workflow | Does |
| --- | --- |
| `apply` | Applies `bootstrap`, generates the Sensor CA, then applies `corpus`, `sensor_writer`, `network`, `sensor`, `honeypots` and `hunt`, in that order. |
| `destroy` | Destroys `hunt`, `honeypots`, `sensor`, `sensor_writer`, `network` and `bootstrap`, in that order, then deletes `pki/`. It never destroys `corpus`. |
| `configure` | Writes the inventory from the Terraform outputs, then runs `site.yml`. |
| `verify` | Runs `verify.yml` against the Sensor and the Honeypots, then the pytest checks of each Honeypot Address, of Containment, of the isolation between Honeypots and of the path from each Honeypot through the Sensor to the Corpus. |
| `apply-hunt` | Applies `hunt` alone. |
| `configure-hunt` | Installs DuckDB and JupyterLab on the Hunt Host and creates the normalising views. |
| `verify-hunt` | Runs the pytest checks of the normalising views, then the Hunt `verify.yml`. Run `verify` first. |
| `hunt-notebook` | Prints the JupyterLab URL with its token and forwards a local port to the Hunt Host over SSM. |
| `refresh-address-registry` | Builds one Registry Release on the workstation and uploads it to the Address Registry. See [Address Registry refresh](#address-registry-refresh). |
| `destroy-corpus` | Destroys `corpus` alone. See [Full teardown](#full-teardown). |

## Provisioning

Do the [prerequisites](../../../README.md#prerequisites) first. The Honeynet keeps its state in the bucket that `live/aws/workloads/bootstrap` creates. Run the commands in this section and in [Teardown](#teardown) from the repository root.

1. Create a key pair for the Honeynet only, at `~/.ssh/honeynet`. Do not use a key that is trusted elsewhere.
2. Set `admin_cidrs` in `sensor/terraform.tfvars`. This file is not in Git.
3. Provision and configure:

   ```sh
   atmos workflow apply -f honeynet      # bootstrap, Sensor CA, corpus, sensor_writer, network, sensor, honeypots, hunt
   atmos workflow configure -f honeynet  # writes the inventory, runs site.yml, issues the Sensor certificate
   atmos workflow verify -f honeynet     # runs verify.yml, then pytest
   ```

   To run one pytest check, start in `live/hetzner/honeynet/ansible`:

   ```sh
   uv run --locked pytest -k <name>
   ```

   The tests are in `ansible/tests/`. A test removes its probe objects in the Corpus, its nftables table and its scratch certificate also when it fails. The tests of a Honeypot run one time for each Honeypot. The tests that look for a record in the Corpus restart Vector on the Sensor. They do not check the Vector batch timer. In IPS mode, the fail-open tests stop Suricata and start it again.

   `bootstrap` creates the Hetzner SSH key and the Honeypot Addresses. The `sensor_writer` root reads the Sensor primary IPv4 by name and the `sensor` root reads each Honeypot Address by name, so `bootstrap` comes before them.

4. Configure and verify the Hunt Host:

   ```sh
   atmos workflow configure-hunt -f honeynet  # installs DuckDB and JupyterLab, creates the normalising views
   atmos workflow verify-hunt -f honeynet     # runs the view tests, then the Hunt verify.yml
   ```

   Run `verify` before `verify-hunt`. `verify-hunt` reads the Session Evidence probe that `verify` sends, and it finds only a probe from the last 7 days.

A workflow stops at the first step that fails, and Atmos prints the command to resume it. Fix the cause, then resume from the failed step. The step names are in [`stacks/workflows/honeynet.yaml`](../../../stacks/workflows/honeynet.yaml). Example:

```sh
atmos workflow apply -f honeynet --from-step apply-hunt
```

The order is fixed:

1. The `apply` workflow generates the Sensor CA in `pki/` on the workstation after `bootstrap` and before `sensor_writer`, if `pki/ca.crt` does not exist. The CA private key does not leave the workstation.
2. The `sensor_writer` apply registers the CA certificate as the Roles Anywhere trust anchor.
3. The `configure` workflow generates the Sensor private key on the Sensor and issues a new Sensor certificate from the CA. Each run issues a new certificate. Nothing on the Sensor renews it.

To plan one root, run Atmos directly. The `sensor_writer` root reads `pki/ca.crt` and the Sensor primary IP at plan, so `pki/` and `bootstrap` must exist:

```sh
atmos terraform plan aws/workloads/honeynet/sensor_writer -s aws-workloads
```

## Teardown

The `destroy` workflow removes `hunt`, `honeypots`, `sensor`, `sensor_writer`, `network` and `bootstrap` in that order, then deletes `pki/`. It never destroys `corpus`, so the Corpus keeps its telemetry. The next `apply` generates a new CA, and Hetzner gives new Honeypot Addresses. `sensor_writer` puts the Sensor primary IPv4 in the writer role permission policy. See [ADR-0022](../../../docs/adr/0022-the-corpus-outlives-the-honeynet.md) and [ADR-0023](../../../docs/adr/0023-the-bootstrap-root-is-disposable-and-the-sensor-address-is-read-at-apply.md).

The workflow does not turn off delete protection. Do these steps by hand first:

1. Decide what to do with the Log Volume. To keep it, remove it from the `sensor` state. To delete it, set `delete_protection = false` and apply. See [Rules](#rules).
2. Set `delete_protection = false` on `hcloud_primary_ip.sensor` and on the `honeypot_address` module in `bootstrap/main.tf`, then apply `bootstrap`:

   ```sh
   atmos terraform apply hetzner/honeynet/bootstrap -s hetzner-honeynet
   ```

3. Run the Teardown:

   ```sh
   atmos workflow destroy -f honeynet
   ```

4. Set `delete_protection` back to `true` before the next `apply`.

### Full teardown

A full teardown deletes the Corpus, all retained telemetry and the Address Registry. It is not part of a Teardown. [ADR-0022](../../../docs/adr/0022-the-corpus-outlives-the-honeynet.md) keeps `corpus` across a Teardown.

`destroy-corpus` is the only workflow that destroys `corpus`. It needs no Hetzner resource and no `pki/`, so you can run it before or after a [Teardown](#teardown). Run each step in this order:

1. Empty the Corpus bucket and the Address Registry bucket by hand, including all object versions and delete markers. The buckets are versioned. `destroy-corpus` does not empty them, and it stops with an error while a bucket holds objects.
2. `atmos workflow destroy-corpus -f honeynet`
3. Do the [Teardown](#teardown), if the Honeynet exists. This also deletes the Hetzner SSH key.

## Operation

- **EveBox.** Open an SSH local forward, then go to `http://localhost:5636`:

  ```sh
  ssh -i ~/.ssh/honeynet -p 2222 -L 5636:127.0.0.1:5636 admin@<sensor_public_ipv4>
  ```

- **IDS or IPS.** Set `suricata_mode` in `ansible/playbooks/group_vars/all.yml`, then run `atmos workflow configure -f honeynet`. nftables does not change.
- **Rule updates.** A systemd timer runs `suricata-update` daily for ET Open.
- **Rules from a Hunt.** Add the rule to `ansible/roles/suricata/templates/local.rules.j2`:
  - Use the action `alert`, so that the Honeypot still records the session.
  - Give it a SID between `suricata_hunt_sid_min` and `suricata_hunt_sid_max` in `ansible/playbooks/group_vars/all.yml`, and a `msg` that starts with `HONEYNET HUNT`.
  - Match the commands, not an address or a URL. The repository is public.
  - Increase `rev` when you change a rule.

  Then run `atmos workflow configure -f honeynet` and `atmos workflow verify -f honeynet`. `verify` fails when a local rule does not load. To count the alerts, query `hunt_rule_hits` on the Hunt Host.
- **Hunt.** To start, run or stop the Hunt Host on its own, see the [`hunt` README](../../aws/workloads/honeynet/hunt/README.md).
- **Hunt notebook.** Run `atmos workflow hunt-notebook -f honeynet`, then open the URL that it prints. Press Ctrl+C to close the forward. See [Notebook](../../aws/workloads/honeynet/hunt/README.md#notebook).

### Cowrie fetches

Cowrie writes a `cowrie.session.file_download` or `cowrie.session.file_download.failed` event when it starts a fetch. In these cases it starts no fetch:

| Case | Result |
| --- | --- |
| More requests to one host in 60 seconds than `cowrie_fetch_rate_limit_requests` in [`roles/cowrie/defaults/main.yml`](./ansible/roles/cowrie/defaults/main.yml) | Cowrie simulates a timeout. The limit is for each command and applies to all sessions together. |
| A host name that does not resolve, or an address that is not public | Cowrie simulates a DNS failure. |
| An option that the Cowrie `wget` or `curl` does not know, for example `curl -k`, `curl -f` or `wget --no-check-certificate` | The command stops with a usage error. This is a [Cowrie limitation](https://github.com/cowrie/cowrie/pull/40862). |
| `wget -O` with a path in a directory that does not exist | The command stops with an error. |
| A command after `nohup` | Cowrie versions before 3.1.13 do not run the command. This is a [Cowrie limitation](https://github.com/cowrie/cowrie/blob/v3.1.12/src/cowrie/commands/nohup.py). |

Cowrie versions before 3.1.13 write no download event in the first two cases. Later versions write a `cowrie.session.file_download.failed` event with an `error` field.

To find these sessions, see [Fetch attempts](../../aws/workloads/honeynet/hunt/README.md#fetch-attempts).

### Cowrie Telnet input

Cowrie writes a `cowrie.command.input` event for each command in a Telnet session. In these cases it loses input after a successful login:

| Client behavior | Result |
| --- | --- |
| `IAC DO ECHO` before the login, and no answer to the later `WONT ECHO` | All commands are lost. After the password, Cowrie sends `WONT ECHO` and discards each line until the answer comes. If no answer comes, the login completes only when the connection closes. This is a [Cowrie limitation](https://github.com/cowrie/cowrie/blob/v3.1.14/src/cowrie/telnet/userauth.py), and no Cowrie setting prevents it. |
| An invalid byte after `IAC` | Cowrie writes a `cowrie.telnet.error` event and closes the session. |
| Ctrl+D alone on an empty line | Cowrie closes the session. |
| A Telnet subnegotiation with no end | All later input is lost. |
| A last line with no line end | That line is lost. |
| A command split between the packet with the password and the next packet | The first part is lost. |

Cowrie does not lose complete lines that the client sends before the shell starts.

To find these sessions, see [Lost Telnet input](../../aws/workloads/honeynet/hunt/README.md#lost-telnet-input).

### Cowrie TTY logs

Cowrie writes the input and the output of each shell and exec command to a TTY log. The `cowrie-tty-export` service on each Honeypot writes the frames of each closed log as NDJSON records, and Vector sends them to the Corpus as the source `cowrie_tty`. To read the output, see [Session output](../../aws/workloads/honeynet/hunt/README.md#session-output).

- **Duplicates.** Cowrie deletes a closed log when a log with the same input exists, although the output can differ. The service makes a hard link to each log when Cowrie creates it, so it keeps the data of both.
- **Session ID.** The name of an SSH log holds the session ID. The name of a Telnet log holds `None`. For a Telnet log, the service takes the session from the `cowrie.log.closed` event in `cowrie.json` that has the same open time, close time and output size.
- **Client data.** The records hold the data of output frames only. For an input frame or an exec command frame, they hold the time, the direction and the length. See the amendment of [ADR-0020](../../../docs/adr/0020-the-corpus-keeps-source-records-verbatim.md).
- **Outbox.** The service writes one file for each log. Vector removes the file after it read it. When Vector does not read, the service stops at the `cowrie_tty_export_outbox_max_*` limits in [`roles/cowrie_tty_export/defaults/main.yml`](./ansible/roles/cowrie_tty_export/defaults/main.yml) and keeps the links. The links use disk space until the export.

These limits apply:

- The terminal echo repeats typed characters in the output. Thus the output can hold text that the client typed.
- A log that closes while the service is stopped can be lost. A `configure` run that changes the service restarts it.
- Two Telnet sessions that open and close at the same millisecond with the same output size can exchange their session IDs.
- A Telnet log that has no `cowrie.log.closed` event, for example after a Cowrie crash, gets the session `null`.
- A log that Cowrie did not close is exported after `cowrie_tty_export_stale_seconds` without a write.

### Address Registry refresh

The Hunt views read one pinned Registry Release. The pins are the `corpus_views_address_registry_*` values in [`roles/corpus_views/defaults/main.yml`](../../aws/workloads/honeynet/hunt/ansible/roles/corpus_views/defaults/main.yml). DB-IP keeps only the current and the previous month online, so upload a month before it goes offline. The `corpus` root must exist. The Honeynet and the Hunt Host need not exist.

Do these steps from the repository root:

1. Open the DB-IP download pages for [IP to ASN Lite](https://db-ip.com/db/download/ip-to-asn-lite) and [IP to Country Lite](https://db-ip.com/db/download/ip-to-country-lite). Copy the SHA1 of the CSV file of each for the month.
2. Run the workflow with the Operator profile:

   ```sh
   export ADDRESS_REGISTRY_MONTH=YYYY-MM
   export ADDRESS_REGISTRY_ASN_SHA1=<sha1 of the ASN file>
   export ADDRESS_REGISTRY_COUNTRY_SHA1=<sha1 of the country file>
   atmos workflow refresh-address-registry -f honeynet
   ```

   The workflow checks each decompressed CSV file against the SHA1 before the build. For the pinned month, it checks each download against the pinned sha256 instead and needs no SHA1. It also checks the Parquet file against the pinned sha256 before the upload.
3. Compare the printed SHA1 values with the DB-IP download pages again.
4. Copy the printed pins into `roles/corpus_views/defaults/main.yml` and commit them.
5. Run `atmos workflow configure-hunt -f honeynet`, then `atmos workflow verify-hunt -f honeynet`, when the Hunt Host exists.

An upload never replaces a month. A second run for the same month stops at the upload, and the object does not change.

IP Geolocation by [DB-IP](https://db-ip.com).

## Rules

- User data owns sysctl and nftables on all hosts. Ansible only checks them.
- A change to the honeypot ports, the DNAT or the nftables rules of the Sensor replaces the Sensor. A change to the nftables rules of the Honeypots replaces every Honeypot. Run `atmos workflow configure -f honeynet` again after the replacement.
- To add a honeypot port, add it to `honeypot_tcp_ports` in the Sensor root. If the port is below 1024, also map it in `honeypot_port_redirects` in `stacks/_honeynet-defaults.yaml`. Port 445 is the exception: the Sensor forwards it unchanged, so that Suricata sees the port that ET Open SMB rules name, and Docker on the Honeypot maps it.
- To change the number of Honeypots, set `honeypot_count` in `stacks/_honeynet-defaults.yaml`. Each Honeypot needs a Persona in `ansible/playbooks/host_vars/<Honeypot>.yml`. Apply `bootstrap`, `sensor` and `honeypots`, in that order. Terraform replaces the Sensor. Then run `configure`.
- To remove a Honeypot, first set `delete_protection = false` on the `honeypot_address` module and apply `bootstrap`. Then decrease `honeypot_count`, and apply `honeypots`, `sensor` and `bootstrap`, in that order. Set `delete_protection` back to `true` and apply `bootstrap` again.
- Do not open Containment. Send new outbound protocols to the Sinkhole.
- The Honeynet collects no malware samples.
- To revoke the Sensor credential, see [Operation](../../aws/workloads/honeynet/sensor_writer/README.md#operation) in the `sensor_writer` README. There is no CRL.
- Terraform shuts the Sensor down before it deletes it, so that systemd stops Suricata, EveBox and Vector and unmounts the Log Volume. If the apply warns that the server did not finish shutting down gracefully, the last records in `eve.json` can be damaged. Check `eve.json` for lines that are not valid JSON. See [ADR-0036](../../../docs/adr/0036-terraform-shuts-the-sensor-down-before-the-log-volume-moves.md).
- The Log Volume has delete protection. To destroy the Sensor and keep the logs, run `atmos terraform state rm hetzner/honeynet/sensor -s hetzner-honeynet module.sensor_log_volume.hcloud_volume.this` before the `destroy` workflow. Before the next `apply`, import it again with `atmos terraform import hetzner/honeynet/sensor -s hetzner-honeynet module.sensor_log_volume.hcloud_volume.this <volume_id>`.
- To delete the Log Volume, set `delete_protection = false` on the `sensor_log_volume` module, apply `sensor`, then run the `destroy` workflow.
- Every banner and identity comes from `honeypot_persona`. It joins `honeypot_release` in `ansible/playbooks/group_vars/all.yml`, which every Persona shares, and `honeypot_identity` in `ansible/playbooks/host_vars/<Honeypot>.yml`. Do not set a banner in a role. The port 445 reply makes no Persona claim. It is `opencanary_smb_reply` in `group_vars/all.yml`.
- The Sinkhole response body comes from `sinkhole_response_body` in `ansible/vars/sinkhole.yml`. The Hunt also reads this file. See the `sinkholed` rule in the [Hunt README](../../aws/workloads/honeynet/hunt/README.md#rules).

## Decisions

- [ADR-0013](../../../docs/adr/0013-suricata-runs-on-an-inline-sensor-that-enforces-containment.md): inline Sensor and Containment
- [ADR-0014](../../../docs/adr/0014-a-static-queue-bypass-rule-keeps-the-sensor-network-in-user-data.md): static `queue bypass` rule
- [ADR-0015](../../../docs/adr/0015-opencanary-replaces-dionaea-and-port-445-becomes-a-dark-port.md): OpenCanary replaces Dionaea
- [ADR-0016](../../../docs/adr/0016-the-sinkhole-runs-in-rootless-podman-on-the-sensor.md): the Sinkhole
- [ADR-0017](../../../docs/adr/0017-the-sensor-logs-live-on-a-volume-that-outlives-the-sensor.md): the Log Volume
- [ADR-0019](../../../docs/adr/0019-the-sensor-holds-no-long-lived-aws-credential.md): the Sensor credential
- [ADR-0024](../../../docs/adr/0024-the-address-registry-lives-outside-the-corpus.md): the Address Registry
- [ADR-0026](../../../docs/adr/0026-the-hostile-hosts-run-on-hetzner-and-the-retained-data-on-aws.md): the split between Hetzner and AWS
- [ADR-0027](../../../docs/adr/0027-the-sensor-writer-is-disposable-and-the-corpus-root-stands-alone.md): the Sensor writer root
- [ADR-0030](../../../docs/adr/0030-port-445-answers-with-an-opencanary-tcp-banner.md): the TCP banner on port 445
- [ADR-0033](../../../docs/adr/0033-the-shape-of-a-check-decides-between-pytest-and-ansible.md): the shape of a check decides between pytest and Ansible
- [ADR-0034](../../../docs/adr/0034-each-honeypot-has-its-own-persona.md): one Persona for each Honeypot
- [ADR-0035](../../../docs/adr/0035-honeypot-addresses-are-floating-ips-on-the-one-sensor.md): the Honeypot Addresses
- [ADR-0036](../../../docs/adr/0036-terraform-shuts-the-sensor-down-before-the-log-volume-moves.md): the Sensor shutdown before the Log Volume moves
- [ADR-0038](../../../docs/adr/0038-pytest-with-testinfra-checks-the-path-into-the-corpus.md): pytest checks the path into the Corpus
- [ADR-0039](../../../docs/adr/0039-the-corpus-is-in-the-workloads-account.md): the Corpus is in the Workloads account
