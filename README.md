# ARANEA

ARANEA is a scientific-evidence platform for food and beverage companies. A
product owner declares what they actually do—ingredients, quantities, process
steps and conditions, in their own words. ARANEA investigates the scientific
literature to fill knowledge gaps, verifies citation identifiers and metadata
against authoritative sources, and keeps provenance and certainty attached to
every assertion. DatosCol then reviews the sources, supporting passages and
wording before publication.

**Nothing is claimed without backing.** A model-generated statement is not, by
itself, evidence. Unresolved citations remain pending and inconsistent ones are
flagged as mismatches; DatosCol reviews and validates the result. Laboratory
measurements retain their own provenance rather than being presented as
literature estimates. Each company's private records are isolated from every
other company's.

Repository: <https://github.com/gabalzate/Aranea> · Main development branch:
`main` · User-facing interface: Spanish.

## Architecture at a glance

ARANEA is a **Django modular monolith**, not a collection of microservices:

- **Django + server-rendered templates + HTMX** for accounts, product records,
  review queues, the ontology workshop and private downloads. HTMX and
  Cytoscape.js are vendored locally; there is no Node build or runtime CDN.
- **PostgreSQL + pgvector** for tenant records, the structured scientific
  acervo, ontology versions, embeddings and telemetry. Semantic retrieval uses
  model-specific embeddings and exact cosine distance.
- **`investigacion`**, a Django-free Python package, for Pydantic AI inference
  through **NaN.builders**, academic search, deterministic citation
  verification, egress de-identification and resumable research checkpoints.
  It receives authorized context from Django and does not access the database.
- **WeasyPrint** for distributor evidence PDFs, plus validated private storage
  and download of laboratory report PDFs.
- A **dark operational interface with mint accents**, editorial serif headings,
  grotesque body text and monospaced metadata.
- Foreground **Django management commands** for the scientific workflow. No
  asynchronous worker is installed or configured.

The conceptual model has three levels: a code-defined metamodel, a shared and
governed ontology/acervo, and tenant-owned instances. See
[`docs/arquitectura.md`](docs/arquitectura.md) for the module diagram, research
trust boundaries and governance rules.

## Application map

The following names match `INSTALLED_APPS` in `aranea/settings.py`, except
`investigacion`, which is deliberately a standalone Python package rather than
a Django app.

| Module | Responsibility |
| --- | --- |
| `cuentas` | Companies (`Empresa`), custom users, authentication, tenant-scoped querysets and superuser-only account administration |
| `productos` | Products, draft/frozen versions, ingredients, ordered process steps, parameters, maquila/missing-data marks and version comparison |
| `investigacion` | OpenAlex, Crossref, Europe PMC and PubMed clients; NaN inference and embeddings; fail-closed citation verification; passage retrieval; egress filtering; four-step resumable research runs |
| `informes` | Diagnosis execution, assertions with provenance/certainty and review layers, dependency lineage, derived-version conclusion reuse, DatosCol review and publication |
| `ontologia` | Shared structured acervo, dynamic concepts/relations/synonyms, pgvector semantic search, governance, workshop and graph, and OWL/SKOS export |
| `composicion` | Deterministic quantity × acervo-transformation estimates with inherited provenance/certainty, plus ranked improvement options |
| `atributos` | Candidate attributes, regulatory declarations and mechanistic hypotheses with per-candidate evidence requirements |
| `decisiones` | Investment decisions with the range rule; starts molecular screening or laboratory-assay workflows |
| `cribado` | Screening requests and pairs, ZIP package export with manifest, and validated, checksummed, idempotent CSV/JSON result import |
| `evidencia` | Branded distributor evidence PDFs with fixed legends, approval gates and download suspension on invalidation |
| `validacion` | Laboratories, samples/lots, private report PDF upload/download and measured analytical results routed into review |
| `telemetria` | Usage milestones, attempt costs, reviewer work, acervo-resolution records and aggregate operational analytics |

## End-to-end workflow

The implemented domain flow is:

1. **Formula and process.** The owner creates a product and an editable draft
   version, records ingredients and quantities, describes ordered process
   steps, and marks third-party operations or missing parameters. Saving a form
   does not start an analysis.
2. **Diagnosis.** Requesting diagnosis freezes the version idempotently. The
   `diagnosticar` command investigates each operation through the egress
   boundary, verifies candidate citations and stores assertions in an execution.
3. **Review and publication.** A report revision enters DatosCol's queue.
   Reviewers inspect assertions, citations and passages, record the applicable
   bibliographic/structural/mechanistic checks, correct with a reason or return
   the revision, and publish with reviewer/date audit information. The owner
   reads published content; publication is the human gate, not model output.
4. **Composition.** `componer` calculates the finished-product estimate from
   ingredient quantities and applicable acervo transformations. Results carry
   provenance and certainty and enter review.
5. **Improvements.** After a published diagnosis, `mejorar` generates options
   with expected benefit, risk and a way to verify the change, ranked by
   explicit relevance criteria, and routes them through review.
6. **Attributes and declarations.** After published composition, `atributos`
   generates candidates from acervo and regulatory rules, including hypotheses
   and each candidate's screening, measurement or regulatory-review needs.
7. **Decision.** `decidir` records `cribado`, `ensayo` or `no_invertir`, the
   owner's range rule and an optional result. A screening decision creates a
   request; an assay decision creates the laboratory sample workflow.
8. **Evidence acquisition, when required.** Screening is exported, computed
   outside ARANEA and imported without third-party cluster credentials.
   Laboratory PDFs and measured results remain associated with sample, lot and
   product version and return to review. Neither screening nor an assay is
   mandatory for every product.
9. **Distributor evidence PDF.** DatosCol approves distributor-facing text and
   backing. WeasyPrint renders each claim with provenance, certainty and
   applicable conditions together; invalidation blocks further downloads.
10. **Versions.** Recipe/process corrections create derived drafts. The version
    comparison shows ingredient, process and revision-history changes;
    dependency-aware diagnosis reuse preserves valid conclusions and reopens
    affected ones for renewed review.

The browser currently covers product/formula management, diagnosis status and
publication, DatosCol review, the ontology workshop, laboratory pages and
evidence download. Composition, improvements, attributes, decisions and
screening interchange are operated through management commands and the back
office; they are not a background job system.

## Management commands

Run commands from the repository root with the database and environment
configured. `PRODUCT_ID` is numeric. For commands with `--empresa`, `COMPANY`
is the exact company name or its numeric ID. Live research and embeddings
require `NAN_API_KEY`, can incur provider cost and make external requests.

The main scientific sequence is:

```sh
uv run python manage.py diagnosticar PRODUCT_ID --empresa COMPANY
uv run python manage.py componer PRODUCT_ID --empresa COMPANY
uv run python manage.py mejorar PRODUCT_ID --empresa COMPANY
uv run python manage.py atributos PRODUCT_ID --empresa COMPANY
uv run python manage.py decidir PRODUCT_ID --empresa COMPANY \
  --tipo ensayo --regla "Measure the lot before communicating this attribute" \
  --resultado "Assay requested" --laboratorio LABORATORY_NAME_OR_ID
```

`diagnosticar` selects the latest draft, falling back to the latest version.
The other product commands select the latest frozen version, falling back to
the latest version. `decidir --tipo` accepts `cribado`, `ensayo` or
`no_invertir`; `--resultado` and `--laboratorio` are optional command flags,
subject to the decision service's validation.

The remaining commands are:

| Command | Purpose |
| --- | --- |
| `uv run python manage.py exportar_cribado SOLICITUD_ID [DESTINO]` | Export one screening request as a ZIP; defaults to `<package_id>.zip` |
| `uv run python manage.py importar_cribado SOLICITUD_ID ARCHIVO` | Validate and import a CSV/JSON result file idempotently |
| `uv run python manage.py respaldar_aseveraciones [--empresa COMPANY]` | Backfill supporting passages for existing bibliographic assertions that lack them |
| `uv run python manage.py aceptacion` | Run seven deterministic end-to-end acceptance checks with local controlled research; roll back all scenario data and verify the kefir reference snapshot is unchanged |
| `uv run python manage.py regenerar_embeddings` | Regenerate and completely replace active-concept/synonym vectors for the configured embedding model |
| `uv run python manage.py enriquecer_ontologia [--empresa COMPANY] [--producto ID]` | Enrich the sourced **Maní de limón** drying case and classify its specific process step; defaults are company `Test1`, product `10`, so supply both for another intended target |
| `uv run python manage.py exportar_ontologia --out PATH [--format FORMAT]` | Export the active ontology with `FORMAT` set to `turtle`, `xml` or `both`; `both` writes `.ttl` and `.rdf` from the supplied base path |

These are operator-managed foreground commands: the deployment does not
schedule, enqueue or automatically retry them.

## Configuration

Django settings and the research package read environment variables. An
optional `.env` in the repository root is loaded automatically; variables
already exported in the shell take precedence. Never commit `.env` or API keys.

```dotenv
DJANGO_SECRET_KEY=change-me-in-production
DJANGO_DEBUG=true
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1
DJANGO_DB_NAME=aranea
DJANGO_DB_USER=
DJANGO_DB_PASSWORD=
DJANGO_DB_HOST=
DJANGO_DB_PORT=

# Required only for live inference and embedding generation
NAN_API_KEY=
NAN_BASE_URL=https://api.nan.builders/v1
NAN_MODEL=qwen4-max
NAN_EMBEDDING_MODEL=qwen3-embedding
OPENALEX_MAILTO=
```

| Variable | Meaning and default |
| --- | --- |
| `DJANGO_SECRET_KEY` | Sessions and signing. With debug on or during tests, an unset key has a development-only fallback. With debug off, startup fails if it is missing or a placeholder; production requires a random secret. |
| `DJANGO_DEBUG` | `true`, `1` or `yes` enables debug; default is off. Keep it off in production. |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated hosts; default `localhost,127.0.0.1`. |
| `DJANGO_DB_NAME` | PostgreSQL database; default `aranea`. |
| `DJANGO_DB_USER`, `DJANGO_DB_PASSWORD` | Database credentials; empty user means the OS user over a local socket. |
| `DJANGO_DB_HOST`, `DJANGO_DB_PORT` | Empty host means local socket; empty port uses PostgreSQL's default. |
| `NAN_API_KEY` | NaN.builders key, required for live research and embeddings but not ordinary CRUD. Excluded from settings repr; never log it. |
| `NAN_BASE_URL` | Inference endpoint; default `https://api.nan.builders/v1`. |
| `NAN_MODEL` | Inference model; default `qwen4-max`. |
| `NAN_EMBEDDING_MODEL` | Embedding model; default `qwen3-embedding`. Vectors from different models are not comparable. |
| `OPENALEX_MAILTO` | Optional contact for the OpenAlex polite pool. |

Generate a Django secret with:

```sh
uv run python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

## Local setup and run

Prerequisites:

- Python 3.14 or newer and [uv](https://docs.astral.sh/uv/);
- PostgreSQL with the **pgvector** extension available;
- permission to create the development/test databases and the `vector`
  extension (the ontology migration runs `CREATE EXTENSION vector`).

Debug is off by default. Either export `DJANGO_DEBUG=true` or use the `.env`
example above for local development.

```sh
# 1. Install locked dependencies (creates .venv)
uv sync

# 2. Create the development database once; skip if it already exists
createdb aranea

# 3. Apply migrations, including pgvector setup
DJANGO_DEBUG=true uv run python manage.py migrate

# 4. One-off: create the operator company for DatosCol staff
DJANGO_DEBUG=true uv run python manage.py shell -c 'from cuentas.models import Empresa; Empresa.objects.get_or_create(nombre="DatosCol", defaults={"categoria": "operador"})'

# 5. Create a staff superuser belonging to that company
DJANGO_DEBUG=true uv run python manage.py createsuperuser --username <name> --empresa "DatosCol"
# Non-interactive: also set DJANGO_SUPERUSER_PASSWORD and pass --noinput

# 6. Start the development server
DJANGO_DEBUG=true uv run python manage.py runserver
```

Open <http://127.0.0.1:8000/> or <http://127.0.0.1:8000/admin/>.
DatosCol currently creates companies and users through the superuser-only
admin; no credentials ship with the repository, and the planned self-service
company approval/cancellation lifecycle is not implemented.

## Tests and functional acceptance

Run the complete automated suite with:

```sh
uv run python manage.py test
```

Tests use a throwaway PostgreSQL database (normally `test_aranea`), not the
development database; pgvector must be available there too. The research suite
uses mocked/test models by default rather than requiring live inference.

After migrating a development database, the separate acceptance command
exercises a new operation without code changes, a full flow without molecular
screening, tenant isolation, failure/resume, reviewer return, post-publication
invalidation and cumulative egress blocking:

```sh
DJANGO_DEBUG=true uv run python manage.py aceptacion
```

It uses deterministic local research and rolls back its scenario data. Run both
the suite and acceptance command in the target environment before treating a
release as verified.

## Design system

The implemented visual direction is **editorial dark + operational mint**:

- near-black background (`#0a0a0c`), layered panels, off-white text and muted
  technical metadata;
- mint (`#2fe6a0`) and soft mint (`#8ff5c9`) for evidence/status accents,
  links, focus rings and the ARANEA network mark;
- Helvetica/Arial-style grotesque for body text, Georgia-style serif for major
  headings, and system monospace for status, labels and record metadata;
- responsive server-rendered screens, visible keyboard focus, Spanish labels
  and confirmation/error messages;
- HTMX enhancements with ordinary HTML form fallbacks; locally vendored
  Cytoscape.js for the ontology graph.

The canonical tokens and components live in `static/css/aranea.css`; the base
shell is `templates/base.html`. Visual exploration artifacts are under
`design/aranea-visual/`.

## Deployment

See **[`deploy/README.md`](deploy/README.md)** for the authoritative deployment
procedure. The repository includes Docker Compose assets for Gunicorn/Django,
PostgreSQL 18 + pgvector, Metabase OSS and Caddy as the sole public ingress,
plus private-media handling and encrypted PostgreSQL backup/restore scripts.
Encrypted backup and recovery details are in `deploy/backup-restore.md`.

The Hetzner server has **not** been provisioned or tested. Live DNS/TLS,
Metabase dashboards, off-host/media recovery, production security verification
and go-live approval remain operational work. There is deliberately no worker
service: a future Procrastinate implementation requires application changes,
schema, retries and monitoring before a worker container is useful.

## Documentation

- [Architecture overview](docs/arquitectura.md)
- [Development plan](docs/plan-desarrollo.md)
- [Work plan and unit dependencies](docs/plan-trabajo.md)
- [Dynamic ontology and evidence model](docs/ontologia.md)
- [Telemetry and analytics proposal](docs/telemetria.md)
- [Kefir research demonstration and review material](docs/casos/)
- [Production deployment](deploy/README.md)
- [Feature specifications and recorded development evidence](odd/tasks/)

## Current status

**Implemented in the repository:** tenant-scoped accounts and product records;
formula/process and version-comparison screens; the independent research
package and citation/egress controls; diagnosis, review, publication and
conclusion reuse; the governed ontology/acervo with semantic search, workshop,
graph and OWL/SKOS export; composition, improvements, attributes and decisions;
screening interchange; laboratory validation; evidence PDFs; telemetry records
and aggregate indicators; the dark+mint UI; and deployment/backup artifacts.

**Verification assets:** automated tests live beside the Django apps and in
`investigacion/tests/`; `aceptacion` provides a repeatable functional check;
`odd/tasks/` records historical test and feature evidence; and `docs/casos/`
contains the kefir demonstration and review worksheets. These assets do not
replace a fresh test run, DatosCol scientific sign-off, a complete comparative
model benchmark or real-customer production acceptance.

**Deferred or external:** Wompi billing, transactional email, the actual
Hetzner/Coolify server and live Metabase connection, and the asynchronous
worker. Company self-registration/approval/cancellation and the planned
execution/report foreign key to a specific ontology version are also not yet
implemented. Formal INVIMA regulatory signing is outside ARANEA's v1 scope.
