# Hunt

The `hunt` root owns the Hunt Host, a disposable EC2 instance that runs DuckDB queries against the Corpus. It parses content that an attacker controls, so it has its own VPC and accepts no inbound connections. For the environment, see the [Honeynet README](../../../hetzner/honeynet/README.md). For the terms, see [CONTEXT.md](../../../hetzner/honeynet/CONTEXT.md).

## Ansible

Ansible configures the Hunt Host over SSM only. The `configure-hunt` workflow runs `site.yml`, and `verify-hunt` runs the view tests and `verify.yml`.

The view tests run the view SQL in a local DuckDB on made-up records. They need no Hunt Host. To run them, start in `live/aws/honeynet/hunt/ansible`:

```sh
uv run --locked pytest
```

## Views

The database holds views only. Every query reads the Corpus over S3, so a rewritten view runs again over all stored records with no reprocessing.

The columns are in [`views.sql.j2`](./ansible/roles/corpus_views/templates/views.sql.j2), and its comments give the join rules.

| View | Holds |
| --- | --- |
| `corpus_records` | Every Corpus record, verbatim |
| `suricata_events`, `suricata_alerts`, `suricata_flows` | Suricata EVE records |
| `cowrie_events`, `opencanary_events` | Honeypot records |
| `honeypot_sessions` | Honeypot sessions, with the command and download counts of Cowrie |
| `flow_sessions` | Suricata flows joined to the Honeypot sessions |
| `alert_sessions` | Suricata alerts with their flow and Honeypot session |
| `honeypot_sessions_enriched`, `suricata_alerts_enriched` | The base view, with the owner and the country of `src_ip` |
| `session_techniques` | The MITRE ATT&CK techniques that a session suggests. See [ATT&CK techniques](#attck-techniques). |
| `hunt_rule_hits` | The alert counts of each Suricata rule from a Hunt |
| `corpus_coverage` | The collection time and the record count of each `source`, `host` and `dt` |
| `address_registry` | The IPv4 ranges of the pinned Registry Release |

## Provisioning

The Honeynet `apply` workflow includes this root. To provision the Hunt Host alone, run these commands from the repository root:

```sh
atmos workflow apply-hunt -f honeynet
atmos workflow configure-hunt -f honeynet
atmos workflow verify-hunt -f honeynet
```

`verify-hunt` needs a Honeynet `verify` run from the last 7 days.

## Run a Hunt

Open an SSM session from the repository root, then run `hunt`:

```sh
atmos terraform init aws/honeynet/hunt -s honeynet
aws ssm start-session --target "$(atmos terraform output aws/honeynet/hunt -s honeynet --skip-init -- -raw hunt_host_instance_id)"
hunt
```

Each `hunt` session and each notebook kernel has the memory limit `duckdb_memory_limit`, in [`roles/duckdb/defaults/main.yml`](./ansible/roles/duckdb/defaults/main.yml). Two large queries at the same time can use all the memory of the Hunt Host.

Filter on `dt` so that a query reads only the partitions it needs. To compare counts across periods, divide by the collection time in `corpus_coverage`.

The Honeynet `verify` workflow writes its own traffic into the Corpus. To exclude it, add `WHERE NOT verification`. A view with the `verification` column reads all Cowrie records, also when the query filters on `dt`.

The Sinkhole returns one fixed body to every HTTP and HTTPS request, so all the downloads that it answered have one `shasum`. To group downloads by payload, add `WHERE NOT sinkholed`. The Sinkhole answers ports 80 and 443 only, so a loader that uses a different port gives a `cowrie.session.file_download.failed` record.

The owner columns come from the pinned Registry Release, not from the event date. An IPv6 address gives NULL. `country_code` is where the range is located, not where the AS is registered. To add the owner to another view, join `address_registry` on `address_owner(<address>) >= ip_from` with an `ASOF LEFT JOIN`.

### Notebook

JupyterLab runs on the Hunt Host. To open it, run this command from the repository root and go to the URL that it prints:

```sh
atmos workflow hunt-notebook -f honeynet
```

The workflow forwards local port 8888 until Ctrl+C. To use a different port, set `HUNT_NOTEBOOK_LOCAL_PORT`.

Each new kernel has an open DuckDB connection, `con`:

```python
con.sql("SELECT * FROM flow_sessions WHERE dt = current_date LIMIT 20").df()
```

To get rows with a `TIMESTAMPTZ` column, use `.df()`. `.fetchall()` fails on that type because the environment does not have `pytz`.

After `configure-hunt` changes the views or the session settings, restart the kernel to use them.

Notebooks stay in `/var/lib/hunt-notebook/notebooks` on the Hunt Host. Download a notebook before you destroy the Hunt Host.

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

Cowrie can run a fetch command and write no download event. The causes are in [Cowrie fetches](../../../hetzner/honeynet/README.md#cowrie-fetches). To list the sessions with a fetch command and no download event:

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

### ATT&CK techniques

A row in `session_techniques` is a hint that a session used a technique, not proof. The `evidence` column tells how the row matched:

| `evidence` | Match |
| --- | --- |
| `pattern` | A pattern matched the input of a Cowrie command |
| `event` | The Cowrie event type is the evidence, for example a download that succeeded or failed |
| `threshold` | The failed logins of one source address in one `dt` reached a threshold |

Cowrie writes each failed login in its own session, so a `threshold` row applies to a source address and its `session_id` is NULL. The patterns are in the view `session_technique_patterns`. The thresholds are in [`roles/corpus_views/defaults/main.yml`](./ansible/roles/corpus_views/defaults/main.yml).

## Teardown

From the repository root:

```sh
atmos terraform destroy aws/honeynet/hunt -s honeynet
```

The Corpus does not change.

## Rules

- `corpus_bucket_prefix` and `address_registry_bucket_prefix` must match the same variables in the `corpus` root. `corpus_bucket_prefix` must also match in the `sensor_writer` root.
- `hunt_host_instance_type` must be arm64, to match the AMI.
- The `duckdb` version in the `notebook` role's [`pyproject.toml`](./ansible/roles/notebook/files/pyproject.toml) and `uv.lock`, and in the [`pyproject.toml`](./ansible/pyproject.toml) and `uv.lock` of the tests, must be `duckdb_version` in the `duckdb` role. Change them together.
- `honeypot_private_ip` gives the private IP of a Honeypot, and `honeypot_name` gives the name for a private IP. Both use `honeypot_1_host_number` in `stacks/_honeynet-defaults.yaml` and `corpus_views_honeynet_address_prefix`, which must match `network_ip_range` in the `network` root. After a change to one of them, `flow_sessions` does not join the older records, and [`honeypot`](#suricata-records-of-one-honeypot) can be wrong for them.
- The `corpus_views_verification_*` values in [`roles/corpus_views/defaults/main.yml`](./ansible/roles/corpus_views/defaults/main.yml) must match the Honeynet pytest checks, `verify.yml` and `group_vars/all.yml`.
- `corpus_views_hunt_sid_min` and `corpus_views_hunt_sid_max` must match `suricata_hunt_sid_min` and `suricata_hunt_sid_max` in the Honeynet [`group_vars/all.yml`](../../../hetzner/honeynet/ansible/playbooks/group_vars/all.yml).
- The `sinkholed` column compares `shasum` with the SHA-256 of `sinkhole_response_body` in the Honeynet [`vars/sinkhole.yml`](../../../hetzner/honeynet/ansible/vars/sinkhole.yml). After a change to that file, run `configure` and then `configure-hunt`.
- The `tags` must not match the management VPC data source in the Nextcloud root.
- Do not store Corpus data in the hunt database. The Corpus keeps records verbatim, and the views normalise them. See [ADR-0020](../../../../docs/adr/0020-the-corpus-keeps-source-records-verbatim.md).
- After a change to the views or their defaults, run `configure-hunt`.
