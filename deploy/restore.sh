#!/usr/bin/env bash
# Decrypt and restore an ARANEA custom-format PostgreSQL backup.
set -euo pipefail

usage() {
    cat <<'EOF'
Usage: deploy/restore.sh [--yes] BACKUP_FILE

WARNING: restoration cleans and replaces objects in the target database.

Environment:
  ARANEA_RESTORE_DB_NAME         Target database (default: ARANEA_DB_NAME or
                                 aranea). The database must already exist.
  ARANEA_DB_NAME                 Application database/default restore target.
  ARANEA_BACKUP_PASSPHRASE       Required non-empty decryption passphrase.
  ARANEA_BACKUP_ENCRYPTOR        Optional age or gpg override. Normally inferred
                                 from the .age or .gpg backup suffix.
  ARANEA_COMPOSE_SERVICE         Optional Compose service (normally db). When set,
                                 pg_restore runs inside that service; otherwise
                                 local pg_restore and standard PG* variables apply.

Without --yes, an interactive terminal is required and the exact target database
name must be typed to confirm. Plaintext is streamed, never written to disk.
EOF
}

assume_yes=0
backup_file=""
while (($# > 0)); do
    case "$1" in
        -h|--help)
            usage
            exit 0
            ;;
        --yes)
            if (( assume_yes )); then
                printf 'ERROR: --yes may only be supplied once.\n' >&2
                exit 2
            fi
            assume_yes=1
            ;;
        --)
            shift
            if (($# != 1)) || [[ -n "$backup_file" ]]; then
                printf 'ERROR: exactly one backup file is required.\n' >&2
                usage >&2
                exit 2
            fi
            backup_file="$1"
            ;;
        -*)
            printf 'ERROR: unknown option: %s\n' "$1" >&2
            usage >&2
            exit 2
            ;;
        *)
            if [[ -n "$backup_file" ]]; then
                printf 'ERROR: exactly one backup file is required.\n' >&2
                usage >&2
                exit 2
            fi
            backup_file="$1"
            ;;
    esac
    shift
done

if [[ -z "$backup_file" ]]; then
    printf 'ERROR: a backup file is required.\n' >&2
    usage >&2
    exit 2
fi
if [[ ! -f "$backup_file" || ! -r "$backup_file" ]]; then
    printf 'ERROR: backup is not a readable regular file: %s\n' "$backup_file" >&2
    exit 1
fi

target_database="${ARANEA_RESTORE_DB_NAME:-${ARANEA_DB_NAME:-aranea}}"
compose_service="${ARANEA_COMPOSE_SERVICE:-}"
if [[ -z "$target_database" ]]; then
    printf 'ERROR: ARANEA_RESTORE_DB_NAME must not be empty.\n' >&2
    exit 2
fi
if [[ -z "${ARANEA_BACKUP_PASSPHRASE:-}" ]]; then
    printf 'ERROR: set ARANEA_BACKUP_PASSPHRASE in the environment.\n' >&2
    exit 2
fi

if [[ -n "${ARANEA_BACKUP_ENCRYPTOR:-}" ]]; then
    encryptor="$ARANEA_BACKUP_ENCRYPTOR"
else
    case "$backup_file" in
        *.age) encryptor="age" ;;
        *.gpg) encryptor="gpg" ;;
        *)
            printf 'ERROR: cannot infer encryptor; use a .age/.gpg file or set ARANEA_BACKUP_ENCRYPTOR.\n' >&2
            exit 2
            ;;
    esac
fi
case "$encryptor" in
    age|gpg) ;;
    *)
        printf 'ERROR: ARANEA_BACKUP_ENCRYPTOR must be age or gpg.\n' >&2
        exit 2
        ;;
esac
if ! command -v "$encryptor" >/dev/null 2>&1; then
    printf 'ERROR: required decryptor is not installed: %s\n' "$encryptor" >&2
    exit 1
fi

if [[ -n "$compose_service" ]]; then
    if ! command -v docker >/dev/null 2>&1; then
        printf 'ERROR: docker is required when ARANEA_COMPOSE_SERVICE is set.\n' >&2
        exit 1
    fi
    docker compose version >/dev/null
elif ! command -v pg_restore >/dev/null 2>&1; then
    printf 'ERROR: pg_restore is required for a direct database connection.\n' >&2
    exit 1
fi

printf 'WARNING: this restores %s into database %s.\n' "$backup_file" "$target_database"
printf 'WARNING: existing objects in the target will be dropped and replaced.\n'
if (( ! assume_yes )); then
    if [[ ! -t 0 ]]; then
        printf 'ERROR: interactive confirmation requires a terminal; use --yes for automation.\n' >&2
        exit 2
    fi
    read -r -p "Type the target database name to confirm: " confirmation
    if [[ "$confirmation" != "$target_database" ]]; then
        printf 'Restore cancelled: confirmation did not match.\n' >&2
        exit 1
    fi
fi

run_decrypt() {
    if [[ "$encryptor" == "age" ]]; then
        AGE_PASSPHRASE="$ARANEA_BACKUP_PASSPHRASE" age --decrypt -- "$backup_file"
    else
        gpg --batch --yes --quiet --pinentry-mode loopback --no-symkey-cache \
            --passphrase-fd 3 --decrypt -- "$backup_file" \
            3<<<"$ARANEA_BACKUP_PASSPHRASE"
    fi
}

run_pg_restore() {
    if [[ -n "$compose_service" ]]; then
        # Credentials stay inside the db container and never enter host argv.
        docker compose exec -T "$compose_service" sh -c \
            'PGPASSWORD="$POSTGRES_PASSWORD" exec pg_restore --username "$POSTGRES_USER" --dbname "$1" --format=custom --clean --if-exists --exit-on-error --single-transaction' \
            sh "$target_database"
    else
        pg_restore --dbname "$target_database" --format=custom \
            --clean --if-exists --exit-on-error --single-transaction
    fi
}

printf '[restore] Decrypting with %s and restoring into %s.\n' \
    "$encryptor" "$target_database"
run_decrypt | run_pg_restore
printf '[restore] Completed successfully. Run application-specific verification before resuming traffic.\n'
