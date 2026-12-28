# Encrypted PostgreSQL backup and restore

`backup.sh` creates a PostgreSQL **custom-format** dump of the ARANEA application
database, encrypts it with a symmetric passphrase, and writes it atomically to a
configurable directory. `restore.sh` decrypts a selected archive and restores it
with `pg_restore`. Plaintext dump data is streamed through pipes and is never
written to disk by either script.

These scripts back up only the ARANEA PostgreSQL database. They do **not** back up
Django media, Metabase metadata, or the PostgreSQL data volume. Keep separate
media backups and copy encrypted database archives off-host; a local backup
directory does not protect against server or disk loss.

## Prerequisites and connection modes

Install PostgreSQL 18 client tools and either `age` or `gpg` on the host running
the scripts. PostgreSQL 18 clients are recommended for the PostgreSQL 18 +
pgvector server. The target server must have the same required extensions,
including `vector`, available before a restore.

Two connection modes are supported:

- **Direct (default):** the scripts run local `pg_dump`/`pg_restore` and honor
  standard libpq variables such as `PGHOST`, `PGPORT`, `PGUSER`, `PGPASSWORD`,
  and `PGSSLMODE`. Prefer a root-only `.pgpass` file or a secret manager over an
  interactive shell's history. The configured role needs sufficient privileges
  to read/restore the complete application schema.
- **Compose:** set `ARANEA_COMPOSE_SERVICE=db`. The scripts use
  `docker compose exec -T` and the bootstrap credentials already inside the `db`
  container, so port 5432 remains private. `age`/`gpg` still runs on the host,
  and `ARANEA_BACKUP_DIR` is a host directory. Run from the Compose project root
  and select the intended Compose project/environment first.

Set `ARANEA_DB_NAME` to the source database (default `aranea`). The restore target
is `ARANEA_RESTORE_DB_NAME`, defaulting to `ARANEA_DB_NAME` and then `aranea`.
The restore target must already exist. Required production roles must also exist
before restoring an archive that preserves ownership.

## Encryption and passphrase management

The scripts prefer `age` when it is installed and otherwise use `gpg`. Set
`ARANEA_BACKUP_ENCRYPTOR=age` or `gpg` to override auto-detection. Backup names
end in `.dump.age` or `.dump.gpg`; restore auto-detects the decryptor from that
suffix. GPG uses symmetric AES-256 encryption. Both tools receive the passphrase
through a file descriptor/environment variable, not command-line arguments.

Provide a non-empty passphrase through `ARANEA_BACKUP_PASSPHRASE`. Never commit
it, place it in these scripts, or pass it as a command-line argument. Generate an
independent high-entropy value, for example 32 random bytes encoded as hex, and
store it in a production secret manager. For scheduled jobs, a root-only
systemd environment file outside the repository is acceptable:

```sh
sudo install -d -m 700 /etc/aranea /var/backups/aranea
sudoedit /etc/aranea/backup.env
sudo chmod 600 /etc/aranea/backup.env
```

Example `/etc/aranea/backup.env` (replace the placeholder through the secret
management process; do not use the placeholder as a real key):

```sh
ARANEA_BACKUP_PASSPHRASE=replace-with-independent-high-entropy-passphrase
ARANEA_BACKUP_DIR=/var/backups/aranea
ARANEA_BACKUP_RETENTION_DAYS=30
ARANEA_DB_NAME=aranea
ARANEA_COMPOSE_SERVICE=db
```

Keep a separate off-host copy of the passphrase in the organization's password
or secret manager. Losing it makes every symmetrically encrypted archive
unrecoverable. Anyone with the passphrase and an archive can read the database,
so protect both. Rotate the passphrase according to the organization's key
rotation policy; existing archives still require their original passphrase
unless they are securely decrypted and re-encrypted.

For a manual run, avoid writing the secret to a file or shell history:

```sh
read -r -s -p 'Backup passphrase: ' ARANEA_BACKUP_PASSPHRASE; printf '\n'
export ARANEA_BACKUP_PASSPHRASE
ARANEA_COMPOSE_SERVICE=db ARANEA_BACKUP_DIR=/var/backups/aranea \
    deploy/backup.sh
unset ARANEA_BACKUP_PASSPHRASE
```

## Daily schedule

The timer/service example below assumes the repository is at `/opt/ARANEA` and
uses the environment file described above. Output goes to the systemd journal.

`/etc/systemd/system/aranea-backup.service`:

```ini
[Unit]
Description=Encrypted ARANEA PostgreSQL backup
Requires=docker.service
After=docker.service

[Service]
Type=oneshot
WorkingDirectory=/opt/ARANEA
EnvironmentFile=/etc/aranea/backup.env
ExecStart=/opt/ARANEA/deploy/backup.sh
```

`/etc/systemd/system/aranea-backup.timer`:

```ini
[Unit]
Description=Daily encrypted ARANEA PostgreSQL backup

[Timer]
OnCalendar=*-*-* 02:17:00
Persistent=true

[Install]
WantedBy=timers.target
```

Enable and validate it:

```sh
sudo systemctl daemon-reload
sudo systemctl enable --now aranea-backup.timer
sudo systemctl start aranea-backup.service
sudo systemctl status aranea-backup.service --no-pager
sudo journalctl -u aranea-backup.service --since today --no-pager
sudo systemctl list-timers aranea-backup.timer
```

A cron alternative for `/etc/cron.d/aranea-backup` is:

```cron
17 2 * * * root cd /opt/ARANEA && set -a && . /etc/aranea/backup.env && set +a && /opt/ARANEA/deploy/backup.sh >> /var/log/aranea-backup.log 2>&1
```

Monitor job failures and archive freshness. Schedule a separate encrypted,
authenticated off-host copy and monitor that too. Do not treat a successful local
`pg_dump` as a complete disaster-recovery strategy.

## Retention

`ARANEA_BACKUP_RETENTION_DAYS` defaults to `30`. After each successful backup,
the script deletes matching archives for the same database prefix when they are
older than this many complete 24-hour periods. Only `.dump.age` and `.dump.gpg`
files in the top level of `ARANEA_BACKUP_DIR` are candidates. Set the value to
`0` to disable pruning.

Local pruning does not manage off-host copies. Define off-host retention and
deletion separately, retain enough restore points for the recovery-point
objective, and periodically verify that at least one off-host archive and its
passphrase are available.

## Restore behavior

`restore.sh` requires a readable archive and the correct passphrase. It uses
`pg_restore --clean --if-exists --exit-on-error --single-transaction`: existing
objects in the **target** are dropped and replaced, and restore errors roll back
the restore transaction. This is destructive to the target database. Interactive
use requires typing the exact target database name; `--yes` is the explicit
non-interactive override.

```sh
export ARANEA_BACKUP_PASSPHRASE
ARANEA_RESTORE_DB_NAME=aranea_restore_scratch \
    deploy/restore.sh /var/backups/aranea/aranea_YYYYmmddTHHMMSSZ.dump.gpg
```

For a real production recovery, stop application writes, confirm the selected
archive and target, create the empty target if necessary, restore, run migrations
only if the recovery plan calls for them, verify application data, and resume
traffic deliberately. Never use a production database as the drill scratch.

## Backup-and-restore drill

Run this drill regularly and before go-live. The following local procedure reads
`aranea` but never writes to it. It creates a uniquely named scratch database,
restores the encrypted backup there, compares the row count of the known
`django_migrations` table, and removes only the scratch resources.

Run from the repository root with local PostgreSQL superuser access. The random
passphrase exists only in this shell's environment and is not persisted:

```sh
set -euo pipefail
SCRATCH_DB="aranea_restore_drill_$(date -u +%Y%m%dT%H%M%SZ)_$$"
DRILL_DIR="$(mktemp -d)"
BACKUP_FILE=""
export ARANEA_BACKUP_PASSPHRASE="$(openssl rand -hex 32)"

# 1. Create an isolated target and an encrypted source backup.
createdb "$SCRATCH_DB"
ARANEA_DB_NAME=aranea ARANEA_BACKUP_DIR="$DRILL_DIR" \
    ARANEA_BACKUP_RETENTION_DAYS=30 deploy/backup.sh
BACKUP_FILE="$(find "$DRILL_DIR" -maxdepth 1 -type f \
    -name 'aranea_*.dump.*' -print -quit)"
test -n "$BACKUP_FILE"
test -s "$BACKUP_FILE"
wc -c "$BACKUP_FILE"

# 2. Read the source count, then restore only into the scratch database.
SOURCE_COUNT="$(psql --dbname=aranea --no-psqlrc --tuples-only --no-align \
    --command='SELECT count(*) FROM public.django_migrations;')"
ARANEA_RESTORE_DB_NAME="$SCRATCH_DB" \
    deploy/restore.sh --yes "$BACKUP_FILE"

# 3. Verify the known table in the restored database.
RESTORED_COUNT="$(psql --dbname="$SCRATCH_DB" --no-psqlrc \
    --tuples-only --no-align \
    --command='SELECT count(*) FROM public.django_migrations;')"
printf 'django_migrations source=%s restored=%s\n' \
    "$SOURCE_COUNT" "$RESTORED_COUNT"
test "$SOURCE_COUNT" = "$RESTORED_COUNT"

# 4. Drop only the scratch and remove the temporary encrypted archive.
dropdb "$SCRATCH_DB"
rm -f -- "$BACKUP_FILE"
rmdir -- "$DRILL_DIR"
unset ARANEA_BACKUP_PASSPHRASE BACKUP_FILE SCRATCH_DB DRILL_DIR
```

If the drill is interrupted, inspect the printed variables and clean up only the
unique `aranea_restore_drill_*` database and the `mktemp` directory created by
that run. Do not run a broad wildcard `dropdb` or deletion command.

For a Hetzner Compose drill, set `ARANEA_COMPOSE_SERVICE=db` for both scripts and
create/verify/drop the scratch through `docker compose exec -T db` using the
container's bootstrap credentials. Keep the archive and passphrase on the host,
use a scratch name that cannot be confused with staging or production, and copy
no production secrets into shell history. Record the archive size, restore exit
status, compared table counts, cleanup result, operator, and date as the drill
evidence.
