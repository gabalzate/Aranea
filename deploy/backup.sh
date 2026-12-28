#!/usr/bin/env bash
# Create an encrypted custom-format PostgreSQL backup of the ARANEA database.
set -euo pipefail

usage() {
    cat <<'EOF'
Usage: deploy/backup.sh

Environment:
  ARANEA_DB_NAME                 Database to back up (default: aranea).
  ARANEA_BACKUP_DIR              Destination directory (default: ./backups).
  ARANEA_BACKUP_RETENTION_DAYS   Local retention in days; 0 disables pruning
                                 (default: 30).
  ARANEA_BACKUP_PASSPHRASE       Required non-empty encryption passphrase.
  ARANEA_BACKUP_ENCRYPTOR        Optional: age or gpg. Auto-detection prefers age.
  ARANEA_COMPOSE_SERVICE         Optional Compose service (normally db). When set,
                                 pg_dump runs inside that service; otherwise the
                                 local pg_dump and standard PG* variables are used.

The passphrase is never accepted as an argument or written to a file by this
script. Backups are written atomically with mode 0600.
EOF
}

case "${1:-}" in
    -h|--help)
        usage
        exit 0
        ;;
    "")
        ;;
    *)
        printf 'ERROR: unexpected argument: %s\n' "$1" >&2
        usage >&2
        exit 2
        ;;
esac

database="${ARANEA_DB_NAME:-aranea}"
backup_dir="${ARANEA_BACKUP_DIR:-./backups}"
retention_days="${ARANEA_BACKUP_RETENTION_DAYS:-30}"
compose_service="${ARANEA_COMPOSE_SERVICE:-}"

if [[ -z "$database" ]]; then
    printf 'ERROR: ARANEA_DB_NAME must not be empty.\n' >&2
    exit 2
fi
if [[ ! "$retention_days" =~ ^[0-9]+$ ]]; then
    printf 'ERROR: ARANEA_BACKUP_RETENTION_DAYS must be a non-negative integer.\n' >&2
    exit 2
fi
if [[ -z "${ARANEA_BACKUP_PASSPHRASE:-}" ]]; then
    printf 'ERROR: set ARANEA_BACKUP_PASSPHRASE in the environment.\n' >&2
    exit 2
fi

if [[ -n "${ARANEA_BACKUP_ENCRYPTOR:-}" ]]; then
    encryptor="$ARANEA_BACKUP_ENCRYPTOR"
    case "$encryptor" in
        age|gpg) ;;
        *)
            printf 'ERROR: ARANEA_BACKUP_ENCRYPTOR must be age or gpg.\n' >&2
            exit 2
            ;;
    esac
elif command -v age >/dev/null 2>&1; then
    encryptor="age"
elif command -v gpg >/dev/null 2>&1; then
    encryptor="gpg"
else
    printf 'ERROR: neither age nor gpg is installed.\n' >&2
    exit 1
fi

if ! command -v "$encryptor" >/dev/null 2>&1; then
    printf 'ERROR: requested encryptor is not installed: %s\n' "$encryptor" >&2
    exit 1
fi
if [[ -n "$compose_service" ]]; then
    if ! command -v docker >/dev/null 2>&1; then
        printf 'ERROR: docker is required when ARANEA_COMPOSE_SERVICE is set.\n' >&2
        exit 1
    fi
    docker compose version >/dev/null
elif ! command -v pg_dump >/dev/null 2>&1; then
    printf 'ERROR: pg_dump is required for a direct database connection.\n' >&2
    exit 1
fi

run_pg_dump() {
    if [[ -n "$compose_service" ]]; then
        # Credentials stay inside the db container and never enter host argv.
        docker compose exec -T "$compose_service" sh -c \
            'PGPASSWORD="$POSTGRES_PASSWORD" exec pg_dump --username "$POSTGRES_USER" --dbname "$1" --format=custom' \
            sh "$database"
    else
        pg_dump --dbname "$database" --format=custom
    fi
}

safe_database="${database//[^a-zA-Z0-9._-]/_}"
timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
destination="${backup_dir}/${safe_database}_${timestamp}.dump.${encryptor}"
temporary_file=""

umask 077
mkdir -p -- "$backup_dir"

if [[ -e "$destination" ]]; then
    printf 'ERROR: backup destination already exists: %s\n' "$destination" >&2
    exit 1
fi

temporary_file="$(mktemp "${backup_dir}/.${safe_database}.backup.XXXXXX")"
trap 'rm -f -- "$temporary_file"' EXIT

printf '[backup] Database: %s\n' "$database"
printf '[backup] Encryptor: %s (symmetric)\n' "$encryptor"
printf '[backup] Writing temporary encrypted output in %s\n' "$backup_dir"

if [[ "$encryptor" == "age" ]]; then
    run_pg_dump |
        AGE_PASSPHRASE="$ARANEA_BACKUP_PASSPHRASE" age --encrypt --passphrase \
            >"$temporary_file"
else
    run_pg_dump |
        gpg --batch --yes --quiet --pinentry-mode loopback --no-symkey-cache \
            --passphrase-fd 3 --symmetric --cipher-algo AES256 --output - \
            3<<<"$ARANEA_BACKUP_PASSPHRASE" >"$temporary_file"
fi

if [[ ! -s "$temporary_file" ]]; then
    printf 'ERROR: encrypted backup is empty.\n' >&2
    exit 1
fi

chmod 600 "$temporary_file"
mv -- "$temporary_file" "$destination"
trap - EXIT

backup_size="$(wc -c <"$destination")"
printf '[backup] Created %s (%s bytes).\n' "$destination" "$backup_size"

if (( retention_days > 0 )); then
    printf '[backup] Pruning matching backups older than %s days.\n' "$retention_days"
    find "$backup_dir" -maxdepth 1 -type f \
        \( -name "${safe_database}_*.dump.age" -o -name "${safe_database}_*.dump.gpg" \) \
        -mtime "+$((retention_days - 1))" -print -delete
else
    printf '[backup] Retention pruning disabled (ARANEA_BACKUP_RETENTION_DAYS=0).\n'
fi

printf '[backup] Completed successfully.\n'
