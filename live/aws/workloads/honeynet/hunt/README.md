# Hunt

The `hunt` root owns the Hunt Host, an arm64 EC2 instance of `hunt_host_instance_type` that runs DuckDB queries against the Corpus. The Hunt Host is disposable. It parses content that an attacker controls, so it has its own VPC and accepts no inbound connections. For the environment, see the [Honeynet README](../../../../hetzner/honeynet/README.md). For the terms, see [CONTEXT.md](../../../../hetzner/honeynet/CONTEXT.md).

| Item | Value |
| --- | --- |
| Stack component | `aws/workloads/honeynet/hunt` |
| Stack | `aws-workloads` |
| State key | `aws/workloads/honeynet/hunt/terraform.tfstate` in `tf-state-scottishwidow-workloads` |
| Providers | `aws` |

## Resources

| Module | Owns |
| --- | --- |
| `vpc` | The hunt VPC `10.40.0.0/26` with four subnets in `eu-central-1a`. The Hunt Host uses `public_1`. |
| `hunt_host` | The Hunt Host: Ubuntu 24.04 minimal arm64, a 20 GB encrypted gp3 root volume, a public IPv4 |
| `hunt_host_sg` | The security group: no inbound rules, HTTPS outbound only |
| `hunt_host_role` | The instance role: SSM Session Manager, and `s3:ListBucket` and `s3:GetObject` on the Corpus and on the Address Registry |
| `ssm_scratch` | The scratch bucket for the `aws_ssm` Ansible connection. Objects expire after 1 day. |

This root does not read the `corpus` state. It builds the Corpus bucket name from `corpus_bucket_prefix`, and the Address Registry bucket name from `address_registry_bucket_prefix`, each with the account ID and the region.

## Outputs

| Output | Use |
| --- | --- |
| `hunt_host_instance_id` | The target of an SSM session |
| `ssm_scratch_bucket_name` | The `configure-hunt` and `verify-hunt` workflows export it as `SSM_SCRATCH_BUCKET` |
| `corpus_bucket_name` | The workflows export it as `CORPUS_BUCKET` |
| `address_registry_bucket_name` | The workflows export it as `ADDRESS_REGISTRY_BUCKET` |
| `hunt_vpc_id`, `hunt_host_role_arn`, `ssm_scratch_bucket_region` | Reference only |

## Ansible

Ansible configures the Hunt Host over SSM only. The inventory finds the instance by the tags `Name=hunt-host` and `env=honeynet`.

| Playbook | Does |
| --- | --- |
| `site.yml` | Runs the `duckdb`, `corpus_views` and `notebook` roles |
| `verify.yml` | Checks that the views open, that a `dt` filter reads one partition only, that the Session Evidence probe joins to its Suricata flow and is marked as verification traffic, that `cowrie_session_output` has the server output of that probe session and marks it as verification traffic, that the Sinkhole answered the latest Cowrie download of the verification run, that `session_techniques` has a T1105 row marked as verification traffic for that download session, that the T1497.001 pattern matches a sample shell capability check and no negative sample, that the T1083 and T1562.004 patterns match their positive samples and no negative sample, that the verification run gives no T1083, T1497.001 or T1562.004 row, that `honeypot_sessions` counts one fetch command, one download and one sinkholed download in that session, that `fetch_command_count` gives the expected count for sample inputs, that `honeynet_produced_input` gives the expected mark for sample inputs, that `input_events` does not count the Sinkhole body that the download session ran, that every closed Cowrie session has a duration, that `corpus_coverage` has rows for each source, that the pinned Registry Release gives AS 13335 for `1.1.1.1`, that a 13-month scan completes, that JupyterLab listens on `127.0.0.1` only and refuses a request without the token, that the JupyterLab user cannot write the hunt database or the session file, and that a new notebook kernel reads `flow_sessions`. It also checks that the Operator profile reads the Corpus from the workstation, and that the Registry Release in the Address Registry matches its pinned sha256. |
| `refresh_address_registry.yml` | Runs on the workstation only. Builds one Registry Release and uploads it. The `refresh-address-registry` workflow runs it. See [Address Registry refresh](../../../../hetzner/honeynet/README.md#address-registry-refresh). |

The tests in `ansible/tests/` run the view SQL in a local DuckDB on made-up records. They need no Hunt Host. To run them, start in `live/aws/workloads/honeynet/hunt/ansible`:

```sh
uv run --locked pytest
```

| Role | Does |
| --- | --- |
| `duckdb` | Installs the DuckDB CLI and the `httpfs` and `aws` extensions with pinned checksums, writes the session file with one secret for the Corpus and one for the Address Registry, and installs the `hunt` command |
| `corpus_views` | Creates the normalising views and the `address_owner`, `fetch_command_count`, `honeynet_host_number`, `honeynet_produced_input`, `honeypot_name`, `honeypot_private_ip` and `utf8_text` macros in `/var/lib/hunt/hunt.duckdb`. Its defaults pin the Registry Release. |
| `notebook` | Installs uv with a pinned checksum, the Python environment from [`uv.lock`](./ansible/roles/notebook/files/uv.lock), the JupyterLab service `hunt-notebook` and the IPython startup file that opens `con`. It fails when the `duckdb` version in `uv.lock` is not `duckdb_version`. |

The database holds views only. Every query reads the Corpus over S3, so a rewritten view runs again over all stored records with no reprocessing.

| View | Holds |
| --- | --- |
| `corpus_records` | Every Corpus record, verbatim |
| `suricata_records`, `suricata_events`, `suricata_alerts`, `suricata_flows` | Suricata EVE records. `suricata_alerts.mitre_technique_ids` holds the ATT&CK technique IDs from the rule metadata. `honeypot` in the events, alerts and flows views holds the Honeypot name. See [Suricata records of one Honeypot](#suricata-records-of-one-honeypot). |
| `cowrie_records`, `cowrie_events` | Cowrie records. `cowrie_events.sinkholed` is true for a download that the Sinkhole answered. `cowrie_events.honeynet_produced` is true for an input that the Honeynet itself produced. See [Input from the Honeynet](#input-from-the-honeynet). |
| `cowrie_tty_frames` | One row for each frame of a Cowrie TTY log, in time order. See [Session output](#session-output). |
| `cowrie_session_output` | One row for each `host` and `session_id` of Cowrie with server output. `output` is the text of all its TTY logs. |
| `opencanary_records`, `opencanary_events` | OpenCanary records |
| `honeypot_sessions` | Honeypot sessions from Cowrie and OpenCanary. `successful_logins` counts the successful logins of a Cowrie session. `input_events` counts its inputs, without those that the Honeynet produced. `fetch_commands` counts the `wget`, `curl`, `tftp` and `ftpget` commands in its input that have a URL, address or host name. `download_events` counts its download events, successful and failed. `sinkholed_downloads` counts the downloads that the Sinkhole answered. The five counts are NULL for OpenCanary. See [Fetch attempts](#fetch-attempts) and [Lost Telnet input](#lost-telnet-input). |
| `flow_sessions` | Suricata flows joined to the sessions of the same Honeypot, with `successful_logins`, `input_events`, `fetch_commands`, `download_events` and `sinkholed_downloads` of the session |
| `alert_sessions` | One row for each Suricata alert, with its flow and Honeypot session. The join is on `host`, `flow_id` and `dt`, not on time. `flow_recorded` is false when the flow record is not in the same `dt` as the alert. This includes a flow that has not ended yet and a flow that ends on the next UTC date. When `flow_recorded` is true and `source` is NULL, no Honeypot session matches the flow. |
| `corpus_coverage` | One row for each `source`, `host` and `dt`, with the first and last event time and the record count |
| `address_registry` | The IPv4 ranges of the pinned Registry Release, with `asn`, `as_organisation` and `country_code` |
| `honeypot_sessions_enriched`, `suricata_alerts_enriched` | The base view, and the `asn`, `as_organisation` and `country_code` of `src_ip` |
| `hunt_rule_hits` | One row for each Suricata rule from a Hunt, rule revision and `dt`, with the alert count and the first and last alert time. It excludes verification traffic. The SID range is `corpus_views_hunt_sid_min` and `corpus_views_hunt_sid_max` in [`roles/corpus_views/defaults/main.yml`](./ansible/roles/corpus_views/defaults/main.yml). |
| `session_techniques` | One row for each MITRE ATT&CK technique that Cowrie Session Evidence suggests, for each `host`, `dt`, session and `src_ip`. See [ATT&CK techniques](#attck-techniques). |
| `session_technique_patterns` | The patterns that `session_techniques` matches against the input of each Cowrie command, with `technique_id` and `technique_name` |
| `verification_markers` | The Cowrie records that only the Honeynet verification run sends, with the Operator address and the time |

## Provisioning

The `apply` workflow applies this root last. To provision the Hunt Host alone, run these commands from the repository root:

```sh
atmos workflow apply-hunt -f honeynet      # applies this root
atmos workflow configure-hunt -f honeynet  # installs DuckDB and JupyterLab, creates the views
atmos workflow verify-hunt -f honeynet     # runs the view tests, then verify.yml
```

Run the Honeynet `verify` workflow before `verify-hunt`. `verify-hunt` looks for the Session Evidence probe from the last 7 days.

## Run a Hunt

Open an SSM session from the repository root, then run `hunt`:

```sh
atmos terraform init aws/workloads/honeynet/hunt -s aws-workloads
aws ssm start-session --target "$(atmos terraform output aws/workloads/honeynet/hunt -s aws-workloads --skip-init -- -raw hunt_host_instance_id)"
hunt
```

`hunt` opens the database read-only, loads the Corpus secret from the instance profile and sets a spill directory for the session.

Each `hunt` session and each notebook kernel has a memory limit of 4 GB, `duckdb_memory_limit` in [`roles/duckdb/defaults/main.yml`](./ansible/roles/duckdb/defaults/main.yml). The limit fits the 8 GB of a `t4g.large`, the default of `hunt_host_instance_type` in [`variables.tf`](./variables.tf). Two large queries at the same time can use all the memory of the Hunt Host.

Filter on `dt` so that a query reads only the partitions it needs. To compare counts across periods, divide by the collection time in `corpus_coverage`.

The Honeynet `verify` workflow writes its own traffic into the Corpus, and the Corpus keeps it verbatim. The `*_events` views, the TTY views and every view built on them have a `verification` column. To exclude the verification traffic, add `WHERE NOT verification`. The rule is in the comment above `verification_markers` in [`views.sql.j2`](./ansible/roles/corpus_views/templates/views.sql.j2). The marker values are the `corpus_views_verification_*` values in [`roles/corpus_views/defaults/main.yml`](./ansible/roles/corpus_views/defaults/main.yml). They must match the Honeynet pytest checks, `verify.yml` and `group_vars/all.yml`. A view with the `verification` column reads all Cowrie records, also when the query filters on `dt`.

The Sinkhole returns one fixed body to every HTTP, HTTPS, TFTP and FTP download, so all the downloads that it answered have one `shasum`. To group downloads by payload, add `WHERE NOT sinkholed`. The Sinkhole answers downloads on the standard ports of these protocols only: 80, 443, 69 and 21. A loader that uses a different port gives a `cowrie.session.file_download.failed` record.

The owner columns come from the pinned Registry Release, not from the event date. An IPv6 address gives NULL. `country_code` is where the range is located, not where the AS is registered. To add the owner to another view, join `address_registry` on `address_owner(<address>) >= ip_from` with an `ASOF LEFT JOIN`.

### Notebook

JupyterLab runs on the Hunt Host. To open it, run this command from the repository root and go to the URL that it prints:

```sh
atmos workflow hunt-notebook -f honeynet
```

The workflow reads the JupyterLab token over SSM, then forwards a local port to JupyterLab until Ctrl+C. The local port is 8888. To use a different one, set `HUNT_NOTEBOOK_LOCAL_PORT`. JupyterLab makes a new token each time it starts.

Each new kernel has an open DuckDB connection, `con`, with the same database and session settings as `hunt`. No setup cell is necessary:

```python
con.sql("SELECT * FROM flow_sessions WHERE dt = current_date LIMIT 20").df()
```

To get rows with a `TIMESTAMPTZ` column, use `.df()`. `.fetchall()` fails on that type because the environment does not have `pytz`.

After `configure-hunt` changes the views or the session settings, restart the kernel to use them.

Notebooks stay in `/var/lib/hunt-notebook/notebooks` on the Hunt Host. They are lost when the Hunt Host is destroyed. To keep a notebook, download it from JupyterLab first.

### Suricata records of one Honeypot

Suricata records hold the private IP of the Honeypot, and their `host` is the Sensor. To select one Honeypot, filter on `honeypot`:

```sql
SELECT event_time, src_ip, dest_ip, dest_port, signature
FROM suricata_alerts
WHERE dt >= current_date - 7
    AND honeypot = 'honeypot-2'
    AND NOT verification
ORDER BY event_time;
```

`honeypot` holds the name when the Honeypot is the source or the destination of the record. A Honeypot is the source of its Sinkhole traffic. `honeypot` is NULL when neither end is a Honeypot.

The name comes from the private IP and the current configuration, not from the record. After a change to `honeypot_1_host_number` or the Honeynet range, older records can get a wrong name or NULL.

### Fetch attempts

Cowrie can run a fetch command and write no download event. The causes are in [Cowrie fetches](../../../../hetzner/honeynet/README.md#cowrie-fetches). To list the sessions with a fetch command and no download event:

```sql
SELECT dt, host, session_id, src_ip, session_start, input_events, fetch_commands
FROM honeypot_sessions
WHERE dt >= current_date - 7
    AND fetch_commands > 0
    AND download_events = 0
    AND NOT verification
ORDER BY session_start;
```

`fetch_commands` counts text, not executions. In `wget <url> || curl <url>` it counts two commands, also when the first one succeeds. Cowrie writes the command of `sh -c` as a second input, so that command counts twice.

Cowrie also writes a `cowrie.session.file_download` event with no `url` when a session writes a file through a redirect. `download_events` counts this event, so the query does not list a session that has a skipped fetch and such a file.

### Input from the Honeynet

When a session runs a script file, Cowrie writes the full text of the file as one `cowrie.command.input` record. No field in the record separates this text from text that the client typed. `honeynet_produced` is true when the full input is one of these texts:

| Text | Source |
| --- | --- |
| `sinkhole_response_body` | The Sinkhole |
| `tftp: TFTP: Transfer timed out` | The Cowrie `tftp` command, after a timeout |
| `tftp: Transfer timed out` | The Cowrie `tftp` command, at the rate limit |
| `tftp: <host>: Name or service not known` | The Cowrie `tftp` command, when the host name does not resolve |

`input_events`, `fetch_commands` and the patterns of `session_techniques` ignore these records. `cowrie_events` keeps them.

The column has these limits:

- A script that the client wrote itself counts as input.
- The error texts of `wget`, `curl` and `ftpget`, and the other error texts of `tftp`, are not marked.
- A file that holds one of the texts together with other text is not marked.
- A client that types exactly one of the texts is marked.
- After a change to `sinkhole_response_body`, the records with the previous body are not marked.

### Lost Telnet input

Cowrie can accept a Telnet login and lose the commands that follow. The causes are in [Cowrie Telnet input](../../../../hetzner/honeynet/README.md#cowrie-telnet-input). To list the Telnet sessions with a successful login, no input and more client data than a login alone:

```sql
SELECT
    dt, host, session_id, flow_id, src_ip, session_start, bytes_to_server,
    bytes_to_server - 66 * packets_to_server AS estimated_client_bytes
FROM flow_sessions
WHERE dt >= current_date - 7
    AND source = 'cowrie'
    AND protocol = 'telnet'
    AND successful_logins > 0
    AND input_events = 0
    AND bytes_to_server - 66 * packets_to_server > 100
    AND NOT verification
ORDER BY session_start;
```

`bytes_to_server` comes from the Suricata flow and includes the packet headers, so it is not the payload size. A login that sends one character in each packet can have more bytes than a login with lost commands. The query subtracts 66 bytes for each packet: 14 for Ethernet, 20 for IPv4 and 32 for TCP with timestamps.

The threshold of 100 comes from sessions on a local Cowrie container with Suricata on its interface:

| Session | `bytes_to_server` | Estimated client bytes |
| --- | --- | --- |
| Login alone, with different Telnet options and packet sizes | 486 to 2988 | 24 to 84 |
| Login and two short lost commands | 901 | 43 |
| Login and six lost commands, 111 bytes with the line ends | 732 to 1260 | 138 |

The result is a list of candidates:

- The query misses a session with only a few short commands. To find it, decrease the threshold. The query then also lists logins alone.
- A client that does not use TCP timestamps has 12 bytes less in each packet. In IPS mode, Suricata counts no Ethernet header, which is 14 bytes less. The query then misses sessions until you decrease the 66.
- Long credentials, more than one login attempt and retransmitted packets increase the estimate.

To recognise the `DO ECHO` cause, read the `cowrie_events` of the session. It has both of these signs:

- A `cowrie.telnet.option` event with `command` `DO` and `option_name` `ECHO` in `record`.
- A `cowrie.login.success` event immediately before `cowrie.session.closed`, some milliseconds apart. In a usual session, the login event comes when the client sends the password.

The first sign alone is not sufficient, because a client that answers the negotiation also sends `DO ECHO`.

### Session output

`cowrie_session_output` shows what a client saw in a Cowrie session:

```sql
SELECT output
FROM cowrie_session_output
WHERE host = 'honeypot-1'
    AND session_id = '<session_id>';
```

`cowrie_tty_frames` has the time of each frame. To put the output in order with the commands of the session:

```sql
SELECT event_time, kind, text
FROM (
    SELECT event_time, 'input' AS kind, input AS text, 0 AS seq
    FROM cowrie_events
    WHERE host = 'honeypot-1' AND session = '<session_id>' AND event_id = 'cowrie.command.input'
    UNION ALL
    SELECT event_time, 'output', output, seq
    FROM cowrie_tty_frames
    WHERE host = 'honeypot-1' AND session = '<session_id>' AND direction = 2
)
ORDER BY event_time, kind, seq;
```

These rules apply to both views:

- A byte that is not valid UTF-8 becomes U+FFFD in `output`. `cowrie_tty_frames.data` holds the original bytes.
- The output includes the terminal echo, which repeats typed characters, and terminal control sequences.
- Only output frames have data. The records leave the client data out. For this and for the limits of the source, see [Cowrie TTY logs](../../../../hetzner/honeynet/README.md#cowrie-tty-logs).
- `src_ip` and `verification` come from the Cowrie records of the same `host` and session in every `dt`. When the session has no Cowrie record, `src_ip` is NULL and `verification` is false.
- A filter on `dt` prunes the TTY partitions of `cowrie_tty_frames`. It does not prune those of `cowrie_session_output`, because one row holds the output of a session that crosses midnight UTC. There, `dt` is the date of the first output.

The views open and give no rows while the Corpus has no `cowrie_tty` object. In that state, `verify-hunt` fails at the check of the probe session. Run `configure` and `verify` first.

### ATT&CK techniques

A row in `session_techniques` is a hint that a session used a technique, not proof. The `evidence` column tells how the row matched:

| `evidence` | Match |
| --- | --- |
| `pattern` | A pattern matched an input of a Cowrie session that the Honeynet did not produce |
| `event` | The Cowrie event type is the evidence, for example a download that succeeded or failed |
| `threshold` | The failed logins of one source address in one `dt` reached a threshold |

Cowrie writes each failed login in its own session, so a `threshold` row applies to a source address and its `session_id` is NULL. The patterns are in `session_technique_patterns` in [`views.sql.j2`](./ansible/roles/corpus_views/templates/views.sql.j2). The thresholds are the `corpus_views_brute_force_*` and `corpus_views_spray_min_usernames` values, and the ATT&CK release of the technique names is `corpus_views_attack_version`, in [`roles/corpus_views/defaults/main.yml`](./ansible/roles/corpus_views/defaults/main.yml). After a change to these values, run `configure-hunt`.

## Teardown

From the repository root:

```sh
atmos terraform destroy aws/workloads/honeynet/hunt -s aws-workloads
```

The Corpus does not change. The `destroy` workflow also destroys this root first.

## Rules

- The only transport to the Hunt Host is SSM. There is no SSH key and no inbound port.
- `corpus_bucket_prefix` and `address_registry_bucket_prefix` must match the same variables in the `corpus` root.
- `hunt_host_instance_type` must be arm64, to match the AMI.
- The `duckdb` version in the `notebook` role's [`pyproject.toml`](./ansible/roles/notebook/files/pyproject.toml) and `uv.lock`, and in the [`pyproject.toml`](./ansible/pyproject.toml) and `uv.lock` of the tests, must be `duckdb_version` in the `duckdb` role. Change them together.
- `honeypot_private_ip` gives the private IP of a Honeypot, and `honeypot_name` gives the name for a private IP. Both use `honeypot_1_host_number` in `stacks/_honeynet-defaults.yaml` and `corpus_views_honeynet_address_prefix`, which must match `network_ip_range` in the `network` root. After a change to one of them, `flow_sessions` does not join the older records, and [`honeypot`](#suricata-records-of-one-honeypot) can be wrong for them.
- `corpus_views_hunt_sid_min` and `corpus_views_hunt_sid_max` must match `suricata_hunt_sid_min` and `suricata_hunt_sid_max` in the Honeynet [`group_vars/all.yml`](../../../../hetzner/honeynet/ansible/playbooks/group_vars/all.yml).
- The `sinkholed` column compares `shasum`, and the `honeynet_produced` column compares the hash of the input, with the SHA-256 of `sinkhole_response_body` in the Honeynet [`vars/sinkhole.yml`](../../../../hetzner/honeynet/ansible/vars/sinkhole.yml). After a change to that file, run `configure` and then `configure-hunt`.
- The `tags` must not match the management VPC data source in the Nextcloud root.
- Do not store Corpus data in the hunt database. Change a view in `roles/corpus_views/templates/views.sql.j2`, then run `configure-hunt`.

## Decisions

- [ADR-0020](../../../../../docs/adr/0020-the-corpus-keeps-source-records-verbatim.md): the Corpus keeps source records verbatim
- [ADR-0022](../../../../../docs/adr/0022-the-corpus-outlives-the-honeynet.md): the Corpus outlives the Honeynet, and `corpus_coverage`
- [ADR-0024](../../../../../docs/adr/0024-the-address-registry-lives-outside-the-corpus.md): the Address Registry lives outside the Corpus
- [ADR-0033](../../../../../docs/adr/0033-the-shape-of-a-check-decides-between-pytest-and-ansible.md): the shape of a check decides between pytest and Ansible
- [ADR-0039](../../../../../docs/adr/0039-the-corpus-is-in-the-workloads-account.md): the Corpus is in the Workloads account
