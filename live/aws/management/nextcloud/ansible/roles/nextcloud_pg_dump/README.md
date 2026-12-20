# `nextcloud_pg_dump` role

The role installs a systemd timer that writes the Escape-hatch dump: a gzipped `pg_dumpall` of the Nextcloud AIO PostgreSQL cluster. The dump goes to the root volume, so the nightly EBS snapshot holds it.

The playbook runs this role after `nextcloud_aio`, because the database container must exist.

## Not a restore path

The EBS snapshot is the restore path. See [ADR-0003](../../../../../../../docs/adr/0003-ebs-snapshot-backups-via-dlm.md). All Nextcloud state is on one volume, so a snapshot holds PostgreSQL and the files at the same instant.

The dump does not. Nextcloud keeps the files on the file system and their metadata in PostgreSQL. A dump and a file system from different times do not agree. A file that a user uploads between the two times is on disk, but Nextcloud does not show it. A file that a user deletes between the two times is in the database, but not on disk.

Use the dump only when the PostgreSQL cluster is corrupt and does not replay its WAL. After the restore, repair the file index with `occ files:scan --all`.

## What it does

1. Creates `nextcloud_pg_dump_dir`, with mode `0700` and owner root.
2. Installs `/usr/local/bin/nextcloud-pg-dump.sh`. The script runs `pg_dumpall` in `nextcloud_pg_dump_container` as the user in `POSTGRES_USER` of the container environment.
3. Installs and enables `nextcloud-pg-dump.timer` at `nextcloud_pg_dump_oncalendar`, with `Persistent=true`. A run that the timer misses while the instance is stopped starts at the next boot.
4. Keeps the newest `nextcloud_pg_dump_keep` dumps and deletes the others.

The script writes to a `.partial` file. It renames the file only when the dump ends with the PostgreSQL `dump complete` line, so an incomplete dump never gets the final name. The script uses `set -o pipefail`. Without it, a failed `pg_dumpall` exits 0 through `gzip`.

The daily DLM schedule must start after the timer, so that the snapshot holds the dump. The schedule is the `daily` entry of `next_cloud_backup_schedules` in `live/aws/management/nextcloud/variables.tf`.

## Requires

- `become: true`. The role writes to `/var/backups`, `/usr/local/bin` and `/etc/systemd/system`.
- Docker, with the AIO database container running.

## Variables

See [`defaults/main.yml`](defaults/main.yml).

## Verify

Run these commands on the instance, in an SSM session, as root. Set `DUMP_DIR` to the value of `nextcloud_pg_dump_dir` first.

```sh
systemctl list-timers nextcloud-pg-dump      # the timer has a next run
systemctl start nextcloud-pg-dump.service    # start a run now
journalctl -u nextcloud-pg-dump -n 20        # shows the path and size of the dump
ls -lh "$DUMP_DIR"                           # a pg-YYYY-MM-DD.sql.gz that is not empty
gzip -t "$DUMP_DIR"/pg-*.sql.gz              # the gzip files are intact
```
