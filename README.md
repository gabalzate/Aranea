# ARANEA

Platform for food and beverage companies to analyze how they make their
product, compare it with documented practice, decide what to improve, and
gather evidence for distributors. The owner declares what they do
(ingredients, quantities, process steps in their own words); ARANEA searches
the scientific literature and fills the knowledge gaps with verified
citations; DatosCol reviews and validates every claim before the owner sees
it. Every company's data is isolated from every other company's.

The buildable units of the development plan are implemented. See
`docs/plan-trabajo.md` for the plan and `odd/tasks/` for the per-feature
specifications and evidence. Still deferred (they need external inputs or the
owner): the Hetzner/Coolify server, pgvector semantic search, Wompi billing,
transactional email, the visual design, and the Metabase connection.

## Platform overview

One Django project (`aranea`) with top-level apps:

| App | What it does |
| --- | --- |
| `cuentas` | Companies and users, login, tenant isolation, superuser-only admin |
| `productos` | Product, draft/frozen versions, ingredients, ordered process steps, parameters; version comparison |
| `investigacion` | Django-free research package: academic search (OpenAlex, Crossref, Europe PMC, PubMed), fail-closed citation verifier, egress de-identification filter, Pydantic AI agent on NaN, resumable step runner |
| `informes` | Diagnosis pipeline, assertions with provenance/certainty, the DatosCol review queue and publication, derived-version conclusion reuse |
| `ontologia` | Shared structured acervo and the dynamic ontology with governance (draft versions, retire-not-delete, recurrence, differentiated certification) and the Taller de ontología |
| `composicion` | Composition estimate (quantity × acervo transformations) and ranked improvement options |
| `atributos` | Candidate attributes, regulatory declarations and hypotheses from the acervo and norms |
| `decisiones` | Investment decisions with the range rule, triggering screening or lab assays |
| `cribado` | Screening package export and idempotent result import |
| `validacion` | Lab registry, samples, report PDFs and measured results into review |
| `evidencia` | Distributor evidence PDF (WeasyPrint) with approval and invalidation gates |
| `telemetria` | Usage milestones and read-only operational analytics |

The scientific loop runs through management commands (each takes a product id
and `--empresa`): `diagnosticar`, `componer`, `mejorar`, `atributos`,
`decidir`; screening uses `exportar_cribado` / `importar_cribado`. Inference
uses the NaN.builders API; the key is read from `.env` at runtime and never
logged.

## Stack

- Python 3.14, managed with [uv](https://docs.astral.sh/uv/)
- Django (latest stable) with PostgreSQL (psycopg 3 driver)
- HTMX served from a local file (`static/vendor/htmx.min.js`), no CDN at runtime
- Modular monolith: one Django project (`aranea`) with the top-level apps
  listed above; no extra services

Note: the long-term plan calls for pgvector, but it is not installed on
this machine and this slice does not use it; only plain PostgreSQL is
required.

## Configuration

Settings read everything from environment variables. An optional
`.env` file in the project root (gitignored) is loaded automatically;
variables already exported in the shell always win over `.env`. Example:

```dotenv
DJANGO_SECRET_KEY=change-me-in-production
DJANGO_DEBUG=true
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1
DJANGO_DB_NAME=aranea
DJANGO_DB_USER=
DJANGO_DB_PASSWORD=
DJANGO_DB_HOST=
DJANGO_DB_PORT=
```

| Variable | Meaning | Default | Production |
| --- | --- | --- | --- |
| `DJANGO_SECRET_KEY` | Secret key for sessions and signing | unset: a development-only key is allowed when `DJANGO_DEBUG` is on; **startup fails** with a placeholder or missing key when `DJANGO_DEBUG` is off | **must** be set to a random value |
| `DJANGO_DEBUG` | Debug mode (`true`/`1`/`yes` enables it) | `false` (off) | keep off |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated allowed hosts | `localhost,127.0.0.1` | your domain(s) |
| `DJANGO_DB_NAME` | PostgreSQL database name | `aranea` | your database |
| `DJANGO_DB_USER` | Database user (empty = OS user via local socket) | empty | your database user |
| `DJANGO_DB_PASSWORD` | Database password | empty | your database password |
| `DJANGO_DB_HOST` | Database host (empty = local socket) | empty | your database host |
| `DJANGO_DB_PORT` | Database port (empty = default 5432) | empty | your database port |

Generate a secret key with:

```sh
uv run python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

## Setup

Prerequisites: Python 3.14, uv, and a local PostgreSQL server (the OS user
must be allowed to create databases, e.g. a superuser).

Debug mode is off by default, and the signing key has no built-in default
outside development, so development commands need debug mode enabled.
Either `export DJANGO_DEBUG=true` in your shell or put it in your `.env`
file. `uv run python manage.py test` is the only command that works
without any configuration.

```sh
# 1. Install dependencies (creates .venv and uses uv.lock)
uv sync

# 2. Create the development database (only once; skip if it exists)
createdb aranea

# 3. Apply migrations
DJANGO_DEBUG=true uv run python manage.py migrate

# 4. One-off: create the operator company record for DatosCol staff
#    (superusers belong to a company like every other user)
DJANGO_DEBUG=true uv run python manage.py shell -c 'from cuentas.models import Empresa; Empresa.objects.get_or_create(nombre="DatosCol", defaults={"categoria": "operador"})'

# 5. Create a staff superuser belonging to that company
DJANGO_DEBUG=true uv run python manage.py createsuperuser --username <name> --empresa "DatosCol"
#    Non-interactive: DJANGO_SUPERUSER_PASSWORD=... plus --noinput

# 6. Start the development server
DJANGO_DEBUG=true uv run python manage.py runserver
```

Then open <http://127.0.0.1:8000/> (home page) or <http://127.0.0.1:8000/admin/>
(Django admin).

## Running tests

The whole suite runs with one command:

```sh
uv run python manage.py test
```

Tests create and destroy their own throwaway database (`test_aranea`), so
they never touch development data.

## Accounts and tenant isolation

- `Empresa` is the tenant: a company with `nombre` and `categoria`.
- `Usuario` is the custom user model (`AUTH_USER_MODEL = "cuentas.Usuario"`).
  It extends Django's `AbstractUser` so all of Django's authentication,
  password handling and admin integration keep working, and adds one
  non-null `empresa` foreign key: every user belongs to exactly one company.
  All users of a company have the same permissions; there are no per-user
  roles in this slice.
- Company users log in and out at `/accounts/login/` and `/accounts/logout/`;
  the home page greets them with their company name.
- Until the approval queue exists (unit U2.2, out of scope), DatosCol staff
  create companies and users in the Django admin. A superuser is created
  only via the custom `createsuperuser` command (`--empresa` names the
  operator's company, e.g. "DatosCol"); no credentials ship with the
  repository.
- The `cuentas` admin (companies and users) is restricted to superusers:
  a company user granted `is_staff` and even explicit view permissions gets
  a 403, so only DatosCol staff manage these models.

### How tenant scoping works

`cuentas/managers.py` provides `TenantQuerySet` and `TenantManager`. Any
model that carries a non-null `empresa` foreign key uses the manager as its
default `objects` and serves every company-user read and write through:

```python
Model.objects.for_user(request.user)  # rows of the user's company only
```

`for_user()` returns nothing for anonymous users and never returns rows of
another company, so a company can only ever reach its own data. The
`productos` app reuses this by declaring `objects = TenantManager()` on each
model with a non-null `empresa` FK and routing all queries through
`for_user()` — no per-app isolation code needed.

## Products, formulas and process screens

Logged-in company users manage their products under `/productos/`:

- **Product list** (`/productos/`): the company's own products only, each
  linking to the product's draft version page. The home page links here.
- **New product** (`/productos/new/`): name, food or drink category and
  commercial goal, validated on the server. Creating a product also creates
  its first draft `Version` (number 1, today's date, state `borrador`) in the
  same transaction.
- **Edit product** (`/productos/<id>/edit/`).
- **Draft version page** (`/productos/<id>/`): the working screen for one
  product's formula and process. It manages ingredients (add, edit, remove;
  name required, quantity, unit, supplier and a maquila checkbox optional),
  ordered process steps (add, edit, remove, move up and move down; a step
  has a short type plus an optional free description shown under the type;
  the type is optional too: the owner describes the step in their own words
  and may leave the type empty, in which case the step is shown as
  «Sin clasificar: ARANEA propondrá el tipo» until a later unit proposes a
  type from the description; positions always stay consecutive) and, per
  step, parameters (add, edit, remove; a value can be marked missing). A step executed by a third party
  (maquila) with a missing parameter is highlighted as pending. Saving keeps
  the version in `borrador`; nothing here freezes a version or runs an
  analysis.

Every URL carries only opaque identifiers (primary keys) and every view
resolves its records through `objects.for_user(request.user)`, so a URL of
one company returns 404 for a user of another; anonymous users are
redirected to the login page. Every mutation is a POST that redirects back
to its screen; an invalid form re-renders with errors and saves nothing.
The draft page's mutation forms post through HTMX (served locally) and
update the page without a reload, but every form also works as a plain
HTML form.

The user-facing interface is Spanish only: labels, buttons, page titles,
empty states and messages. Every successful mutation confirms what was
saved with a message from Django's messages framework («Producto creado:
…», «Ingrediente añadido: agua», «Paso movido abajo»), shown above the
page content on full pages and inside the `#draft` fragment after an HTMX
swap. A rejected form shows a short Spanish "not saved" line besides the
per-field errors, and saves nothing.
