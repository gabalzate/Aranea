# ARANEA production security checklist

**Status legend:** **Implemented** means the control exists in the repository;
**Pending** means an operational step or feature is still required. Implemented
controls must still be verified on the real server before accepting customer
data. The server has not yet been provisioned, so deployment verification
remains pending even where code and configuration are present.

## TLS, proxy, and browser protections

- [x] **Implemented — production-only Django security settings.** With
  `DJANGO_DEBUG=false`, and outside test runs, `aranea/settings.py` enables
  secure session and CSRF cookies, `Lax` SameSite cookies, HTTPS redirection,
  one-year HSTS with subdomains and preload, MIME sniffing protection, frame
  denial, and a `same-origin` referrer policy. DEBUG development and
  `manage.py test` retain their non-production behavior.
- [x] **Implemented — Caddy proxy awareness.** Django trusts
  `X-Forwarded-Proto: https` and, by default, `X-Forwarded-Host` only in the
  production gate. This matches Caddy as the sole public ingress and TLS
  endpoint; Gunicorn, PostgreSQL, and Metabase must not be publicly exposed.
  Django continues to validate the forwarded host against `ALLOWED_HOSTS`.
- [ ] **Pending — verify the deployed proxy topology.** If TLS terminates
  anywhere other than the supplied Caddy service, review trusted proxy headers
  and set `DJANGO_USE_X_FORWARDED_HOST=false` unless forwarded hosts are known
  to be safe. Never expose Gunicorn directly while trusting these headers.
- [ ] **Pending — verify public TLS and HSTS.** Confirm both ARANEA and
  Metabase certificates, HTTP-to-HTTPS redirects, renewal, and HSTS headers on
  the actual hostnames. Before submitting for browser preload, ensure every
  subdomain supports HTTPS and that preload is intentional; removal is slow.
  `DJANGO_SECURE_HSTS_SECONDS` defaults to `31536000` and can be set to `0`
  during a deliberate rollback. `DJANGO_SECURE_SSL_REDIRECT` defaults to
  `true`; disabling it leaves secure cookies and the other protections active.

## Identity, secrets, and network exposure

- [ ] **Pending — production allowed hosts.** Set `DJANGO_ALLOWED_HOSTS` to the
  exact public ARANEA hostname (normally `APP_DOMAIN`), with no wildcard.
  Confirm that health checks and every public URL still use an allowed host.
- [x] **Implemented — signing-key fail-closed guard.** Production startup
  rejects a missing, placeholder, or development Django signing key.
- [ ] **Pending — provision and protect production secrets.** Generate an
  independent random `DJANGO_SECRET_KEY`, database passwords, Metabase
  encryption key, and edge-login password hash. Store them only in the
  deployment secret store or an excluded, permission-restricted `.env`; never
  commit or log them. Establish a rotation and revocation procedure.
- [x] **Implemented — database role separation in initialization.** The
  PostgreSQL initialization separates the bootstrap superuser, ARANEA
  application/schema owner, Metabase metadata owner, and read-only analytics
  login. Existing volumes require manual equivalent role changes.
- [ ] **Pending — verify database roles and network ACLs.** On the real stack,
  confirm least-privilege grants, default privileges after migrations/restores,
  firewall rules, and that ports 5432, 8000, and 3000 are not public.

## Metabase

- [x] **Implemented — read-only role and edge authentication configuration.**
  The deployment defines a read-only ARANEA analytics role with a statement
  timeout and a separate Caddy basic-auth gate for Metabase.
- [ ] **Pending — verify Metabase isolation.** Confirm that dashboards use only
  the analytics reader, cannot write or bypass its timeout, and cannot reach a
  published Metabase port directly. Test both Caddy basic auth and Metabase's
  own administrator authentication; neither replaces the other. Prefer
  approved views and review their exposed columns.
- [ ] **Pending — pin and exercise the Metabase release.** Replace the example
  floating image with an approved immutable release or digest and test backup,
  restore, and upgrade procedures.

## Uploads, egress, and tenant isolation

- [x] **Implemented — laboratory PDF validation and private delivery.** Upload
  handling checks the `.pdf` extension, `application/pdf` content type, and PDF
  signature. Invalid files do not replace stored state. Downloads are
  authenticated and tenant-scoped, and Caddy does not publish `/media/`.
- [ ] **Pending — exercise upload limits and abuse handling.** Test valid,
  malformed, oversized, and cross-tenant uploads against the deployed proxy and
  application. Confirm storage quotas and review whether malware scanning or
  stricter size limits are required for the production threat model.
- [x] **Implemented — egress redaction controls and tests.** The research
  pipeline applies `EgressFilter` decisions, including redaction and blocking,
  and has behavior tests for private product, company, and supplier context.
- [ ] **Pending — run the egress acceptance audit on staging.** Exercise
  cumulative-recipe and process disclosure cases with production-like data and
  confirm that logs and provider-bound requests contain no prohibited tenant
  content or credentials.
- [x] **Implemented — tenant-isolation behavior tests.** Account, laboratory,
  report, and evidence tests cover cross-tenant reads, writes, permissions, and
  private downloads.
- [ ] **Pending — pre-release tenant-isolation verification.** Run the relevant
  test suites for every release and manually exercise authenticated PDF
  upload/download with two companies on staging. Investigate any regression as
  release-blocking.

## Recovery, monitoring, and unfinished services

- [ ] **Pending — backup and restore drill.** Configure encrypted off-host
  backups and retention for PostgreSQL and media. Restore both into an isolated
  environment, verify integrity and tenant access, measure recovery time, and
  document the rollback procedure before accepting real data.
- [ ] **Pending — alerting and on-call response.** Add health, certificate,
  disk, backup, database, application-error, and resource alerts; test delivery
  and assign an owner and response runbook. No production alerting is currently
  configured.
- [ ] **Pending — asynchronous worker.** No worker is installed or configured.
  If research work moves out of foreground management commands, add and test a
  worker with explicit concurrency, retries, timeouts, secrets, and monitoring.
- [ ] **Pending — email.** No production email backend or transactional email
  flow is configured. Decide which account and security notifications require
  it, then configure authenticated delivery, secret handling, and delivery
  monitoring without exposing message contents or credentials in logs.

## Go-live record

- [ ] **Pending — final approval.** Record the tested revision, deployment
  date, operators, evidence for every live check, known exceptions, and the
  next backup-restore and certificate-renewal review dates. Do not treat this
  repository checklist alone as proof of production readiness.
