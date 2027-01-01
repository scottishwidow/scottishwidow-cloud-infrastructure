# `nextcloud_pg_dump` role

The role installs a systemd timer that writes the Escape-hatch dump, a gzipped `pg_dumpall` of the Nextcloud AIO PostgreSQL cluster, to the root volume.

## Not a restore path

The EBS snapshot is the restore path. See [ADR-0003](../../../../../../../docs/adr/0003-ebs-snapshot-backups-via-dlm.md). Nextcloud keeps the files on the file system and their metadata in PostgreSQL. A dump and a file system from different times do not agree.

Use the dump only when the PostgreSQL cluster is corrupt and does not replay its WAL. After the restore, repair the file index with `occ files:scan --all`.

## Schedule

The daily DLM schedule must start after the timer, so that the snapshot holds the dump. The schedule is the `daily` entry of `next_cloud_backup_schedules` in `live/aws/management/nextcloud/variables.tf`. The timer is `nextcloud_pg_dump_oncalendar` in [`defaults/main.yml`](defaults/main.yml).

## Verify

Run these commands on the instance, in an SSM session, as root. Set `DUMP_DIR` to the value of `nextcloud_pg_dump_dir` first.

```sh
systemctl list-timers nextcloud-pg-dump      # the timer has a next run
systemctl start nextcloud-pg-dump.service    # start a run now
journalctl -u nextcloud-pg-dump -n 20        # shows the path and size of the dump
ls -lh "$DUMP_DIR"                           # a pg-YYYY-MM-DD.sql.gz that is not empty
gzip -t "$DUMP_DIR"/pg-*.sql.gz              # the gzip files are intact
```
