# Plataforma mínima: empresa, producto, fórmula y proceso

First runnable slice of ARANEA: the owner registers a company, a product, a
draft version, its ingredients and its process steps, and every company's data
is isolated from every other company's.

## Specs

- **S1** (source: user request, 2026-12-23) The user asked: «La plataforma debe tener la opción de meter la empresa y los datos.»
- **S2** (source: user decision, 2026-12-23) The chosen route: «Plataforma mínima primero. Levantar la regla de no código. Decidir solo datos de empresa, producto, fórmula, proceso y aislamiento entre empresas, y construir esas pantallas para que introduzcas tu caso real. El resto se define mientras la usas.»
- **S3** (source: `docs/plan-trabajo.md`, Fase A) The slice covers units UA.2, UA.3 and UA.4: a project that starts locally, company accounts with tenant isolation, and the screens for product, formula and process.
- **S4** (source: `docs/ontologia.md` §3.1) Fields come from the ontology classes `Empresa`, `Producto`, `Version`, `Ingrediente`, `Operacion` and `Parametro`:
  - `Empresa`: nombre, categoría.
  - `Producto`: nombre, categoría de alimento o bebida, objetivo comercial.
  - `Version`: número, estado (`borrador` | `congelada` | `archivada`), fecha, versión de origen, cambios.
  - `Ingrediente`: nombre, cantidad, unidad, proveedor, es de maquila. Cantidad, unidad and proveedor are optional.
  - `Operacion`: tipo, orden, parámetros, ejecutada por tercero, datos aproximados.
  - `Parametro`: nombre, unidad, valor, and whether it is missing.
- **S5** (source: `docs/plan-desarrollo.md` §4.2 #4 and `docs/plan-implementacion.md` Step 2.2 #2) «Every Level-3 model includes a non-null `empresa` FK and uses a tenant-scoped QuerySet manager». Company B cannot read, search or export any record of Company A.
- **S6** (source: `docs/plan-desarrollo.md` §4.1) Stack: Django modular monolith, HTMX, PostgreSQL with pgvector.
- **S7** (source: user feedback after the first real case, 2026-12-23) The user reported: «faltan indicadores de que se han hecho las cosas bien». After every successful save the user sees a confirmation of what was saved; after a rejected form, the reason is shown next to the fields.
- **S8** (source: `docs/plan-desarrollo.md` §3.9 «Español únicamente», confirmed by the first real case) Every label, button, message and page title the user reads is in Spanish.
- **S9** (source: first real case, product Kafir, 2026-12-23) The owner wrote the whole description of the step in the field meant for a short operation type. A process step has two fields: a short type (for example «fermentación») and a free description.
- **S10** (source: user decision, 2026-12-23, reversing L11) «ARANEA debe proponer con base en lo que el dueño escribió». The owner describes each step in their own words; the operation type is optional. When it is empty the platform shows the step as unclassified and ARANEA proposes a type later, which the owner confirms. The proposal itself belongs to a later unit that has the research agent.
- **S11** (source: user correction, 2026-12-23) «datoscol no es experto. SOlo revisa y valida». No person writes an expert diagnosis in advance. ARANEA produces the diagnosis from the scientific literature with verified citations; DatosCol checks that each claim is supported by its source passage.

Out of scope for this slice (tracked in `docs/plan-trabajo.md`): company signup
and the approval queue (U2.2), the cancellation lifecycle (U2.2), analysis,
diagnosis, ontology screens.

## Tasks

| ID | Spec | Route | Commit |
| --- | --- | --- | --- |
| T1 | S3, S6 | Writer: repository, Django project with HTMX, local PostgreSQL with pgvector, migrations, test environment, page inicial | 868248a |
| T2 | S3, S4 (Empresa, Usuario), S5 | Writer: `cuentas` app (Empresa, Usuario), login, tenant-scoped manager, isolation tests; DatosCol creates companies and users in the Django admin | 868248a |
| T3 | S3, S4 (Producto, Version, Ingrediente, Operacion, Parametro), S5 | Writer, part 1: `productos` models with non-null `empresa` FK, `TenantManager`, parent-empresa validation, renumbering helper, migration, model-level isolation tests | 4161017 |
| T3 | S3 | Writer, part 2: HTMX screens for product list, product create/edit, draft version page with ingredients and ordered process steps with maquila marks and missing parameters; navigation link; view-level tests | b5f97df, c3f5877 |
| T4 | S7, S8, S9 | Writer: confirmation messages after every successful mutation, Spanish interface, description field on process steps | a730331 |
| T5 | S10 | Writer: operation type becomes optional; an unclassified step is shown as pending a proposal from ARANEA | c93999e |

## Log

- **L1** (2026-12-23) User: «Pero no necesitamos tener la plataforma para empezar a ahcerlo? La plataforma debe tener la opción de meter la empresa y los datos. Porque necesitamos eso antes de hacer el código?»
- **L2** (2026-12-23) User selected «Plataforma mínima primero» over «Definición recortada» and «Como está el plan».
- **L3** (2026-12-23) Evidence: local environment has Python 3.14.10, uv 0.13.6, PostgreSQL 18.7, Docker 29.10.1 and git 2.56.1. The project folder was not a Git repository.
- **L4** (2026-12-23) Decision by the parent: company signup and approval stay out of this slice; DatosCol creates companies and users in the Django admin until U2.2.
- **L5** (2026-12-23) Independent verification of T1/T2 found: `createsuperuser` failed on the non-null empresa FK; insecure development fallbacks for the signing key and DEBUG applied outside development; the admin was not scoped for non-superuser staff. All three were fixed and pinned with tests (31 tests).
- **L6** (2026-12-23) Decision by the parent: DatosCol staff users belong to an operator company record; the custom `createsuperuser` command requires it by name. pgvector is not installed on the development machine and is not required by this slice.
- **L7** (2026-12-23) Evidence: two attempts to hand task T3 to a writer in one piece ended without a report and without changes. The task was split into models (part 1) and screens (part 2); part 1 completed with 46 tests passing in the full suite.
- **L8** (2026-12-23) Independent verification of T3 found that moving a step mutated on a GET request, contradicting the documented POST-only contract. Fixed with `require_POST` and a regression test; the full suite passes with 74 tests. Not protected by design: `queryset.update()` and `bulk_create()` bypass the parent-empresa check in `save()`; no view uses them.
- **L9** (2026-12-23) Native review of commit 868248a started (lineage `review-7d84de2c65f6a31c`) but stopped: no model is configured for the `review-risk` reviewer in the agent model routing configuration.
- **L10** (2026-12-23) User loaded the first real case in the browser (company Test1, product Kafir, 2 ingredients, 1 step) and reported: «me hace falta interfaz gráfica, pero se que llegará a su momento. También faltan indicadores de que se han hecho las cosas bien». Decision by the parent: visual design is deferred to its own later unit; confirmation messages, Spanish labels and the step description are done now.
- **L11** (2026-12-23) User: «el empresrio no debe tener todo el conocimiento del proceso biologico o quimico de su producto pues no es experto, para eso aranea debe buscar en la literatura científica y llenar esos vacios de conocimiento». The owner declares only what they do (ingredients, quantities, steps and their conditions); ARANEA investigates the chemistry and biology with verified citations; DatosCol writes the expected diagnosis only as a reference to check ARANEA. Asked whether the step type should become optional so ARANEA could propose it later, the user chose to keep the type required for the owner.
- **L12** (2026-12-23) User, reversing L11: «datoscol no es experto. SOlo revisa y valida. Cambiare mi posición anterior ARANEA debe proponer con base en lo que el dueño escribió». Consequences: the operation type is optional for the owner and ARANEA proposes it (S10); no expected diagnosis is written in advance, and the reference for validating ARANEA is the literature it cites (S11). Unit UB.1 of `docs/plan-trabajo.md` is replaced accordingly.
- **L13** (2026-12-23) Native review of the accounts unit (lineage `review-7d84de2c65f6a31c`, base 5f61cb8, candidate 868248a) reached `approved` with reviewers on `nan/qwen4-max` after `kimi-k3.1-pro` failed admission twice. Eight non-blocking advisory findings were returned (tenant create path unscoped, parent-check bypass via update/bulk_create, renumber without atomicity, createsuperuser --noinput missing password, env quote stripping, test-detection substring). The acknowledgement could not burn because the workspace advanced past the reviewed commit while later units were built; the provider offers a fresh review of the current state.
- **L14** (2026-12-23) The six findings were fixed test-first (commit 98e9ac9): scoped create/bulk_create reject another company, the parent guard is documented as a save() guarantee, renumbering is atomic, createsuperuser --noinput without a password raises CommandError, the .env loader strips only matched quote pairs, and test-run detection matches the subcommand position. Full suite: 122 tests.
- **L15** (2026-12-23) A native review of the whole accumulated branch was attempted and refused with `lens_context_budget_exceeded`: the candidate exceeds the reviewer context budget and must be split into smaller commits. Decision by the project owner: defer the native review of the remaining slices (productos models and screens) and continue building. The accounts core (868248a) is already approved; the fixes are tested. The remaining slices stay unreviewed natively for now.
