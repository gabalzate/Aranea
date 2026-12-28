# ARANEA production deployment

This directory prepares ARANEA for a Hetzner server managed either by Coolify
or directly with Docker Compose. The server has not been provisioned or tested
yet. The Compose stack contains exactly four application services:

- **web**: Django served by Gunicorn, with WhiteNoise for collected static
  assets. The container runs as a non-root user.
- **db**: PostgreSQL 18 with pgvector, a persistent volume, and a healthcheck.
- **metabase**: Metabase OSS with its own PostgreSQL metadata database.
- **caddy**: the only public service; it terminates TLS for the application and
  Metabase and adds security headers.

HTTP diagnosis requests now enqueue Procrastinate research in PostgreSQL and
return immediately. The supplied `compose.yaml` still defines only the four
services above: it does **not** yet define a worker service. A production
deployment must run and supervise the worker as a separate process, as described
in section 6 and [the worker guide](../docs/worker.md). The management commands
`diagnosticar`, `componer`, `mejorar`, `atributos`, and `decidir` remain
synchronous operator tools.

## 1. Prepare Hetzner and DNS

1. Create a private Hetzner server with a supported Linux distribution and
   enough disk for PostgreSQL, media, backups, and container images.
2. Install Docker Engine and the Compose plugin for the plain-Compose option,
   or install Coolify and let it manage the Docker host.
3. Create separate staging and production projects, domains, `.env` values,
   databases, and volumes. Never point staging at production volumes.
4. Create public DNS `A`/`AAAA` records for both `APP_DOMAIN` and
   `METABASE_DOMAIN`. Remove an `AAAA` record if IPv6 is not actually routed.
5. Restrict inbound firewall access to SSH, TCP 80, and TCP 443. Restrict SSH
   to administrator addresses where practical. Do **not** publish PostgreSQL
   5432, Gunicorn 8000, or Metabase 3000; Compose exposes them only internally.
6. Arrange off-host backups for the `db_data` and `media` volumes. Caddy's
   certificate volumes should be retained but are replaceable. Test restores
   before accepting customer data.

Caddy needs public HTTP and HTTPS access for certificate issuance and renewal.
It obtains certificates automatically after DNS and firewall configuration are
correct.

## 2. Configure environment variables

For plain Compose, create the environment file at the repository root:

```sh
cp deploy/production.env.example .env
chmod 600 .env
```

Fill every blank required value and replace the example domains. Compose reads
`.env` for interpolation and passes only the explicitly listed variables to
each service. The file is excluded from Docker builds and must never be
committed. In Coolify, enter the same variables in the environment's secret
configuration instead of creating a tracked file.

Generate independent random values, for example:

```sh
openssl rand -base64 48  # DJANGO_SECRET_KEY
openssl rand -hex 32     # each database password; use a new value each time
openssl rand -hex 32     # MB_ENCRYPTION_SECRET_KEY
```

Create the additional Metabase edge-login password hash with:

```sh
docker run --rm caddy:2-alpine caddy hash-password
```

The command prompts for a password without putting it in shell history. Its
bcrypt output contains dollar signs. In a Compose `.env` file, escape each
literal `$` as `$$`; verify how the installed Coolify version handles dollar
escaping when using its environment UI. The Caddy login is an additional gate,
not a replacement for Metabase's own administrator authentication.

### Public and Django settings

| Variable | Required | Purpose |
| --- | --- | --- |
| `APP_DOMAIN` | yes | Public ARANEA hostname, without scheme or path. |
| `METABASE_DOMAIN` | yes | Separate public Metabase hostname. |
| `DJANGO_ALLOWED_HOSTS` | yes | Comma-separated Django hosts; normally `APP_DOMAIN`. |
| `ACME_EMAIL` | yes | Contact used by Caddy for ACME registration. |
| `DJANGO_SECRET_KEY` | yes | Independent random Django signing key. Startup fails safely if it is missing or a placeholder. |
| `GUNICORN_WORKERS` | no | Sync worker count; default `3`. Increase only after measuring CPU and memory. |
| `GUNICORN_TIMEOUT` | no | Web request timeout in seconds; default `120` for potentially slow research-related requests. It does not affect management commands. |
| `GUNICORN_LOG_LEVEL` | no | Gunicorn log level; default `info`. Access and error logs go to stdout/stderr. |
| `GUNICORN_FORWARDED_ALLOW_IPS` | no | Trusted proxy addresses; default `*` is acceptable only because port 8000 is not public and Caddy is the sole intended ingress. |

`DJANGO_DEBUG` is fixed to `false` in Compose. Database host and port are fixed
to `db:5432`; the web service receives no bootstrap-superuser credentials.

### PostgreSQL and Metabase settings

| Variable | Required | Purpose |
| --- | --- | --- |
| `POSTGRES_USER` | no | Bootstrap superuser created by the PostgreSQL image; default `aranea_bootstrap`. Keep its password out of the web service. |
| `POSTGRES_PASSWORD` | yes | Bootstrap-superuser password. |
| `ARANEA_DB_NAME` | no | ARANEA database; default `aranea`. |
| `ARANEA_DB_USER` | no | Non-superuser application/schema-owner role; default `aranea_app`. |
| `ARANEA_DB_PASSWORD` | yes | Application-role password. |
| `METABASE_DB_NAME` | no | Separate database for Metabase's own metadata; default `metabase`. |
| `METABASE_DB_USER` | no | Owner of the Metabase metadata database; default `metabase_app`. |
| `METABASE_DB_PASSWORD` | yes | Metabase metadata-role password. |
| `METABASE_READER_USER` | no | Read-only login for Metabase to query ARANEA; default `aranea_metabase_ro`. |
| `METABASE_READER_PASSWORD` | yes | Read-only analytics-login password. |
| `MB_ENCRYPTION_SECRET_KEY` | yes | Independent key used by Metabase to encrypt stored connection credentials. Back it up securely. |
| `METABASE_BASIC_AUTH_USER` | yes | Additional Caddy gate username for Metabase. |
| `METABASE_BASIC_AUTH_PASSWORD_HASH` | yes | Bcrypt hash from `caddy hash-password`, escaped as described above. |
| `METABASE_IMAGE` | no | Metabase image; the example defaults to `metabase/metabase:latest`. Before production, replace this with an approved immutable release or digest and test upgrades. |

### Research settings

These variables are used by the research package, both from the queue worker
and from synchronous management commands:

| Variable | Required | Purpose |
| --- | --- | --- |
| `NAN_API_KEY` | for inference | NaN.builders API key. Ordinary CRUD can run without it. Never log or commit it. |
| `NAN_BASE_URL` | no | Inference endpoint; default `https://api.nan.builders/v1`. |
| `NAN_MODEL` | no | Inference model; default `qwen4-max`. |
| `NAN_EMBEDDING_MODEL` | no | Embedding model; default `qwen3-embedding`. |
| `OPENALEX_MAILTO` | no | Contact for the OpenAlex polite pool. |

## 3. Database initialization, pgvector, and roles

On the **first start with an empty `db_data` volume**, the PostgreSQL image
runs `deploy/postgres/init/01-databases.sh`. It:

1. activates `CREATE EXTENSION IF NOT EXISTS vector` in the ARANEA database;
2. creates the non-superuser ARANEA role and transfers database ownership to it;
3. creates a separate Metabase metadata database and owner;
4. creates the dedicated Metabase reader login, enforces read-only transactions,
   and sets a 30-second statement timeout.

The bootstrap file also contains broad `public`-schema SELECT grants. Those are
**not** the final analytics permission boundary. After the initial Django
migration, and before configuring Metabase, applying
[`metabase/roles.sql`](metabase/roles.sql) is mandatory even on a new volume. It
creates the configured reader if necessary, rotates its password, revokes every
direct/private-schema privilege and grants SELECT only on the six approved
`analytics` views. The script is idempotent and uses the same Compose environment
variables as the bootstrap:

```sh
# Run from the repository root after python manage.py migrate.
docker compose exec -T db sh -c '
  exec psql --set=ON_ERROR_STOP=1 \
    --username "$POSTGRES_USER" \
    --dbname "$POSTGRES_DB" \
    --set=app_database="$POSTGRES_DB" \
    --set=app_user="$ARANEA_APP_USER" \
    --set=reader_user="$METABASE_READER_USER" \
    --set=reader_password="$METABASE_READER_PASSWORD"
' < deploy/metabase/roles.sql
```

The initialization directory is not rerun for an existing volume. Back up before
changing roles. Re-run the role script after restoring a cluster with different
ownership or changing the approved view set. Never replace it with a blanket
`GRANT SELECT ON ALL TABLES IN SCHEMA public`.

After Metabase starts, create its administrator account and add a PostgreSQL
connection using **host `db`, port `5432`, the ARANEA database, and the
`METABASE_READER_USER` credentials**, exposing only the `analytics` schema. Do
not use the ARANEA application role, the Metabase metadata role, or the bootstrap
superuser for dashboards. The `metabase` database is only Metabase's internal
metadata store. The [Metabase guide](metabase/README.md) contains the full
connection, dashboard, privacy-verification, and AGPL instructions.

## 4. Deploy with plain Docker Compose

Run commands from the repository root on the server:

```sh
# Validate interpolation and Compose structure without printing resolved secrets.
docker compose config --quiet

# Initialize the database before the first migration.
docker compose up -d db
docker compose ps db

# Build the image and apply Django and Procrastinate schema migrations
# explicitly, outside request serving.
docker compose run --rm web python manage.py migrate

# Now apply deploy/metabase/roles.sql as shown in section 3 (required).

# Start web, Metabase, and Caddy (and db if it is not already running).
docker compose up -d
docker compose ps
```

Create the DatosCol operator company and the first superuser interactively:

```sh
docker compose exec web python manage.py shell -c 'from cuentas.models import Empresa; Empresa.objects.get_or_create(nombre="DatosCol", defaults={"categoria": "operador"})'
docker compose exec web python manage.py createsuperuser --username OPERATOR_NAME --empresa DatosCol
```

Do not put a superuser password on a command line or in the committed
environment example. Use the interactive prompt.

For upgrades, take a tested backup, pull the intended source revision, build,
migrate, and restart:

```sh
docker compose build web
docker compose run --rm web python manage.py migrate
# Re-apply deploy/metabase/roles.sql as shown in section 3.
docker compose up -d
docker compose logs --tail=100 web
```

Migrations are intentionally not run automatically in every web replica; this
avoids concurrent migration races and makes backup/rollback timing explicit.
Review each migration's backward compatibility before rolling back code.

## 5. Deploy with Coolify

Coolify can manage this same `compose.yaml` from the `main` branch:

1. Create a Docker Compose resource from the repository, using the repository
   root as the build context and `compose.yaml` as the Compose file.
2. Configure every variable from `deploy/production.env.example` in Coolify's
   environment/secret store. Use different values and volumes for staging and
   production.
3. Select **Caddy as the sole public entry service** and expose only its 80/443
   ports. Keep `APP_DOMAIN` and `METABASE_DOMAIN` consistent with DNS.
4. Avoid duplicate public proxies. Either let this Caddy service terminate TLS
   while Coolify manages the Compose lifecycle, or deliberately configure the
   installed Coolify/Traefik version to route to Caddy. Do not publish `web`,
   `db`, or `metabase` directly. The exact routing UI differs by Coolify
   version and must be checked when the server exists.
5. Persist the named volumes and configure off-host database/media backups.
6. Run migrations through Coolify's one-off terminal/command facility before
   sending traffic to a new release, just as in the plain-Compose procedure.

The provided Caddyfile remains the source of TLS and security-header behavior.
If a future Coolify configuration terminates TLS itself instead, proxy behavior,
forwarded headers, and certificate ownership must be reviewed together rather
than running two competing public edges.

## 6. Static files, private media, and research commands

`collectstatic --noinput` runs at image-build time. `deploy/wsgi.py` wraps the
Django WSGI application with WhiteNoise and serves `/static/`; Caddy proxies
those requests to `web`. No CDN or Node build is required.

`/media/` is **not** publicly served by Caddy. Laboratory PDFs are tenant-private
and are downloaded through Django's authenticated, tenant-scoped views. The
persistent `media` volume is mounted only in `web`. Do not add a public Caddy
`file_server` for this directory.

Run existing research tasks as operator-managed foreground commands, for
example:

```sh
docker compose exec web python manage.py diagnosticar PRODUCT_ID --empresa COMPANY
docker compose exec web python manage.py componer PRODUCT_ID --empresa COMPANY
docker compose exec web python manage.py mejorar PRODUCT_ID --empresa COMPANY
docker compose exec web python manage.py atributos PRODUCT_ID --empresa COMPANY
docker compose exec web python manage.py decidir PRODUCT_ID --empresa COMPANY
```

Their runtime is not limited by Gunicorn's 120-second timeout. Monitor their
output and resource usage. These commands intentionally remain synchronous;
owner-initiated HTTP diagnoses use the asynchronous worker instead.

### Asynchronous worker

The normal `migrate` command applies Procrastinate's packaged Django migrations.
Run it before starting workers for a new release. See
[docs/worker.md](../docs/worker.md) for task names, status behavior, locking,
and the explicit failed-diagnosis resume command.

For a manual foreground worker using the existing Compose image and environment:

```sh
docker compose run --rm web python manage.py procrastinate worker --queues research --concurrency 1
```

For production, add a separately supervised **worker** service using the same
application image and Django/research environment as **web**, with that command
and a dependency on a healthy **db**. It needs no published port. Start one
process per intended worker and keep concurrency at `1` until blocking research
calls and resource use have been measured. The worker is not included in the
current `compose.yaml`, so `docker compose up -d` alone does not process queued
research; this service definition must be supplied and reviewed by the
deployment before relying on asynchronous analysis.

## 7. Pre-go-live checks and known application boundary

Before real customer data is accepted:

- Build and start the stack on the actual server; run migrations, verify both
  HTTPS hostnames, test certificate renewal, and exercise authenticated PDF
  upload/download and tenant-isolation checks.
- Verify Metabase cannot write, cannot read `public.cuentas_empresa` or any
  other private table, and cannot reach the public internet directly through a
  published port. Use the `SET ROLE` check in the Metabase guide.
- Load-test Gunicorn and tune workers/timeouts from measurements. The default
  three sync workers are a starting point, not a capacity guarantee.
- Pin and test an immutable Metabase release, then establish a security-update
  process for all base images.
- Confirm backup restoration and off-host retention for PostgreSQL and media.
- Add and test Django production security settings such as secure session/CSRF
  cookies and explicit proxy/HTTPS settings in `aranea/settings.py`. This
  deployment-only change intentionally does not edit application settings;
  Caddy HSTS and forwarded-protocol handling do not replace those Django
  cookie settings.

Gunicorn and WhiteNoise are pinned production-only packages in the Dockerfile
because they are not currently declared in `pyproject.toml`/`uv.lock`. All
application dependencies still install with `uv sync --locked` from the lockfile.
Moving the two server dependencies into the project's normal dependency
management is a follow-up application change.
