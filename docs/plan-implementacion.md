# ARANEA · Detailed Step-by-Step Implementation Plan

**Approved · 2 de diciembre de 2026 · documento interno de DatosCol**

This implementation plan operationalizes [plan-desarrollo.md](./plan-desarrollo.md) (Borrador 3), [ontologia.md](./ontologia.md) (Borrador 4), and [telemetria.md](./telemetria.md) into concrete engineering phases, tasks, data/security contracts, and exit gates.

> **Governance gate:** Per [plan-desarrollo.md](./plan-desarrollo.md), updated 2026-12-23: the project owner lifted the wait for a complete Phase 0. Work starts with a minimal platform (company, product, formula and process), and each remaining Phase 0 definition is completed just before the phase that needs it; see [plan-trabajo.md](./plan-trabajo.md)**.

---

## Execution Roadmap

```mermaid
flowchart TD
    P0["Phase 0: Pre-Code Definition & Approval Gate (Deliverables #2-#5)"] --> GATE{"Project Owner Approval Gate"}
    GATE --> P1["Phase 1: Bounded investigacion Prototype & Model Eval (Deliverable #6)"]
    P1 --> P2["Phase 2: Hetzner Infra, Django Skeleton & Dynamic Ontology"]
    P2 --> P3["Phase 3: Vertical Slice - Steps 1-2 & Metabase Telemetry (Deliverable #7a)"]
    P3 --> V1{"Vertical Slice Acceptance (First Real Case, Second Product)"}
    V1 --> P4["Phase 4: Full Loop - Composition, Docking, Labs & PDF (Deliverable #7b)"]
    P4 --> P5["Phase 5: Wompi Billing, Hardening & Production Launch"]
    P5 --> P6["Post-v1: Cytoscape Graph, OWL/SKOS Export & Scaling"]
```

---

## Phase 0: Pre-Code Definition & Approval Gate (Deliverables #2–#5)

**Goal:** Eliminate ambiguity in domain knowledge, state machines, privacy boundaries, and data contracts before writing code.

### Step 0.1 — Acervo Catalog & Evaluation Suite (Deliverable #2)
1. **Define the first real case**: a new company and its first product (category, commercial objective, formula and process, available and missing parameters). The earlier pilot analyses (`MANATA`, `KAMBV`) are an optional reference when their material is available.
2. **Build the structured *Acervo* Catalog** (seeded from the first real case and public scientific sources) documenting source, edition, validity date, and applicability conditions for:
   - **Targets & Docking:** `Diana`, `EstructuraDiana` (PDB ID, resolution, co-crystallized ligand, removed cofactors), `CajaBusqueda`, `ControlRedocking` (3-value verdict: *acierta en primera propuesta* / *encuentra la posición pero no la puntúa primera* / *no la reproduce*), and `MetodoCribado` (AutoDock Vina 1.2.7 + `vinardo`, RDKit, Meeko, Open Babel, `reduce`).
   - **Chemistry:** `Compuesto` (PubChem ID, SMILES, mass, torsions), `FamiliaCompuesto`, `Estructura3D`, `OrigenCompuesto`, `TransformacionCompuesto`, and `MotivoExclusion`.
   - **Operations & Parameters:** `TipoOperacion` and `Parametro` typical ranges—explicitly recording per range its source, expiration/validity, and applicability conditions (product category, stage, equipment) per [plan-desarrollo.md §3.4](./plan-desarrollo.md#34-datos-de-maquila-ausentes).
   - **Regulatory & Bibliographic:** `NormaAplicable` (INVIMA articles, conditions, thresholds, fees) and verified `Referencia` records.
3. **Assemble the fixed Evaluation & Competency Suite:**
   - **First real case** competency questions with the known failure traps kept as checks (e.g. valerolactone colon formation; fabricated DOIs). No expert diagnosis is written in advance: the reference is the scientific literature ARANEA finds, and DatosCol checks that each claim is supported by its source.
   - **Second product** with a different profile: the pilot material if it becomes available, otherwise another new company.
   - At least one route of the first case that completes *without* molecular docking.
   - Initial **Competency Questions** ([ontologia.md §6.6](./ontologia.md#66-preguntas-de-competencia)) with expected answers.

### Step 0.2 — Requirements, State Machines, Permissions & Telemetry Sign-off (Deliverable #3)
1. **Specify formal state machines** (allowed transitions, guards, side effects, notifications):
   - `Empresa`: `pendiente_aprobacion` → `activa` → `cancelada_exportacion_30d` → `retenida_12m` → `borrada`.
   - `Version`: `borrador` → `congelada` → `archivada` (plus derived-version per-conclusion dependency check: `reutilizada` vs. `reabierta`).
   - `EjecucionAnalisis`: `pendiente` → `ejecutando` → `fallida` | `completada` (targeting either a frozen `Version` or a draft maquila `Operacion` parameter).
   - `RevisionInforme`: `en_cola` → `en_revision` → `devuelta` | `publicada` | `sustituida` | `invalidada`.
   - `Aseveracion`: 3 explicit review layers (`bibliografica`, `estructural`, `mecanistica` ∈ `pendiente | verificada | observada | no_aplica`) + certainty inheritance rule (`confirmada > probable > plausible > hipotesis > descartada`).
   - `SolicitudCribado`: `solicitada` → `exportada` → `en_ejecucion_externa` → `importada` → `verificada`.
   - `Muestra` / `ResultadoAnalitico`: `solicitada` → `enviada` → `informe_cargado` → `verificado`.
   - `FichaEvidencia`: `en_revision` → `aprobada_vigente` → `suspendida_invalidacion` → `sustituida`.
2. **Define RBAC & Tenant Isolation Matrix:**
   - Client users: equal permissions strictly scoped to `empresa_id`.
   - DatosCol staff: standard reviewer (approves reports in CREYENTES; certifies routine ontology changes) vs. second-reviewer sign-off required for `Diana`/`ControlRedocking` and `NormaAplicable`/INVIMA ([ontologia.md §7.3](./ontologia.md#73-reglas-que-la-interfaz-hace-cumplir)).
3. **Walk through all 6 Paper Acceptance Cases** ([plan-desarrollo.md §5.1](./plan-desarrollo.md#51-casos-de-aceptación-en-papel)) and the telemetry paper examples ([telemetria.md §2 & §4](./telemetria.md#2-qué-habría-que-guardar)) with DatosCol reviewers.
4. **Finalize remaining operational parameters:**
   - Confirm the [telemetria.md](./telemetria.md) parameters in the paper walkthrough. Their values were fixed on 2026-12-23: 30-day observation window, internal reviewer rate of COP 90,000/h, 12-month retention for operational measurement (no limit for product aggregates), and a minimum of 3 companies per cohort.
   - Queue library: **Procrastinate** over PostgreSQL (decided 2026-12-23; [plan-desarrollo.md §6.2 #5](./plan-desarrollo.md#62-técnicas)) for mature Postgres `LISTEN/NOTIFY`, locking, retries, and clean Django integration.

### Step 0.3 — Conceptual Data Model & Agent I/O Contracts (Deliverable #4)
1. **Design the 3-tier PostgreSQL schema:**
   - **Tier A — Level 3 Client Records (strict `empresa_id` FK):** `Empresa`, `Usuario`, `Producto`, `Version`, `Ingrediente`, `Operacion`, `OperacionParametro`, `EjecucionAnalisis`, `PasoInvestigacion`, `RevisionInforme`, `Aseveracion`, `AseveracionDependencia`, `AtributoCandidato`, `Declaracion`, `Hipotesis`, `Decision`, `OpcionMejora`, `SolicitudCribado`, `ParCribado`, `Muestra`, `ResultadoAnalitico`, `FichaEvidencia`, `AvisoInvalidacion`, `Suscripcion`.
   - **Tier B — Level 2 Structured Acervo (shared, versioned):** `Compuesto`, `Estructura3D`, `Diana`, `EstructuraDiana`, `CajaBusqueda`, `ControlRedocking`, `MetodoCribado`, `MotivoExclusion`, `NormaAplicable`, `Referencia`, `ParametroRango`.
   - **Tier C — Level 2 Dynamic Ontology (data-driven):** `VersionOntologia`, `Concepto` (Spanish primary name, status `candidato | activo | retirado`, optional external IDs for `ChEBI`/`FoodOn`/`PO2`/`UniProt`/`PDB`), `Sinonimo` (including English canonical synonym), `Relacion`, `Propuesta` (with private link to originating client record visible only under tenant access), `Contradiccion`, `EmbeddingVector` (separate table keyed by `embedding_model` + flexible vector dimension), `PreguntaCompetencia`.
2. **Define Data-Minimization & Egress Contracts** ([plan-desarrollo.md §3.10](./plan-desarrollo.md#310-confidencialidad-ontología-interna-y-política-de-inferencia)):
   - Specify strict Pydantic input/output schemas for each agent task (`maquila_estimate`, `operation_compare`, `mechanistic_query`, `improvement_query`, `attribute_hypothesis`).
   - Specify the **egress policy validator**: strips company, brand, product, and supplier identifiers; blocks full recipe proportions and full process sequences *both per call and cumulatively across calls in the same task*; emits an explicit `escalar_revision_interna` signal when a question cannot be answered without violating the boundary.
3. **Define Fixed Docking Package & Result Formats** ([plan-desarrollo.md §3.8](./plan-desarrollo.md#38-cribado-molecular)):
   - Export bundle: `manifest.json` (`package_id`, `solicitud_id`, `version_id`, `ontology_version_id`, Vina/vinardo parameters, seeds, exhaustiveness) + ligand SMILES/3D structures + target PDB/box specs.
   - Import file: validated CSV/JSON referencing `package_id` + `version_id` + per-pair scores + checksum for idempotent re-import.

### Step 0.4 — Governance & Compliance Approval Gate (Deliverable #5)
- No retention confirmation is requested from **NaN.builders** or its underlying providers: by decision of the project owner (2026-12-23), its models are used at the owner's discretion, and the egress contracts of Step 0.3 remain the control on what leaves the server ([plan-desarrollo.md §6.2 #2](./plan-desarrollo.md#62-técnicas)).
- Finalize **Hetzner** server specs; **Coolify** manages deployment (decided 2026-12-23).
- **Exit Gate:** Explicit sign-off from the project owner authorizing code & Prototype #6.

---

## Phase 1: Bounded `investigacion` Prototype & Model Evaluation (Deliverable #6)

**Goal:** De-risk the hardest scientific & technical component—Pydantic AI over NaN.builders, deterministic citation verification, egress minimization, and unit economics—before building web scaffolding.

### Step 1.1 — Standalone `investigacion` Python Package
- Create an isolated Python package (zero Django imports; typed Pydantic v2 models) wired to **Pydantic AI** using an OpenAI-compatible provider pointed at **NaN.builders** via configuration.
- Build custom research tools ([plan-desarrollo.md §4.2 #1](./plan-desarrollo.md#42-el-agente-de-investigación)):
  - Academic indices: **OpenAlex**, **Europe PMC**, **Crossref**, **PubMed** clients with rate-limit backoff and structured metadata extraction.
  - Web search (**Tavily**) & clean page reader (returning URL, title, retrieval date, and extracted passage spans).
  - Cached **EBI OLS** client (FoodOn, ChEBI, PO2) backed by a local cache store so external outages don't break runs.

### Step 1.2 — Deterministic Citation Verifier (`plan-desarrollo.md §4.2 #2`)
- Implement non-LLM verification logic:
  - Resolve every DOI via Crossref and every PMID via PubMed/Europe PMC; reconstruct canonical citations exclusively from authoritative metadata (never from LLM text).
  - Fetch abstracts and open-access full-text excerpts (via Europe PMC / OpenAlex) to attach exact passage/table + location alongside every claim.
  - For official regulatory citations (INVIMA), validate structured identifier, edition/year, and URL/hash.
  - **Fail-closed rule:** Any citation that cannot be resolved marks the claim `pendiente` or drops it—preventing fabricated DOIs/authors.

### Step 1.3 — Data-Egress Guard & Resumable Step Runner
- Implement the **egress filter** enforcing [plan-desarrollo.md §3.10](./plan-desarrollo.md#310-confidencialidad-ontología-interna-y-política-de-inferencia):
  - Reject payloads containing forbidden identifiers, full ingredient ratios, or full multi-step sequences.
  - Track cumulative disclosed fields per task ID so multiple calls cannot collectively reconstruct a recipe.
- Implement the 4-stage resumable pipeline (`plan` → `busqueda` → `sintesis` → `verificacion`) persisting per-step artifacts, model ID, prompt version, token counts, latency, API cost, and per-element resolution classification (`acervo` | `nuevo` | `mixto` | `pendiente`).

### Step 1.4 — Benchmark Evaluation (First Case)
- Run every useful LLM and embedding model available through **NaN.builders**, including the externally served ones, against the fixed evaluation cases from Step 0.1.
- Score every candidate on:
  1. Citation resolution rate & zero fabricated DOIs.
  2. Passage entailment accuracy (reviewed by DatosCol).
  3. Spanish scientific fluency & strict Pydantic schema compliance.
  4. Cost per approved diagnosis & runtime latency.
- **Exit Gate:** Select default LLM + embedding models and search sources; confirm unit-cost assumptions to inform commercial pricing tiers ([plan-desarrollo.md §6.1 #1](./plan-desarrollo.md#61-del-producto)).

---

## Phase 2: Hetzner Infrastructure, Django Skeleton & Dynamic Ontology

**Goal:** Stand up secure production-grade infrastructure, multi-tenant foundations, and the data-driven ontology workshop (lists & detail views).

### Step 2.1 — Hetzner Server & Coolify Provisioning
1. Provision private **Hetzner** server(s) (separate `staging` and `production` environments, UFW firewall exposing only 80/443, SSH key-only access).
2. Configure **Coolify** (decided 2026-12-23) managing:
   - `web`: Django app (Gunicorn + HTMX static assets via WhiteNoise).
   - `worker`: PostgreSQL-backed background worker (`Procrastinate`) running `investigacion` tasks.
   - `db`: **PostgreSQL + `pgvector`** with automated encrypted daily backups and verified restore procedure.
   - `metabase`: Self-hosted **Metabase OSS** (restricted to DatosCol network/VPN or reverse-proxy auth, connected strictly via a dedicated read-only DB role).
3. Configure **transactional email** (SPF, DKIM, DMARC, and bounce-webhook/logging support for [plan-desarrollo.md §3.5](./plan-desarrollo.md#35-cuentas-permisos-y-cancelación)).

### Step 2.2 — Django Modular Monolith & Multi-Tenant Foundation
1. Scaffold Django modular monolith with the apps in [plan-desarrollo.md §4.3](./plan-desarrollo.md#43-módulos): `cuentas`, `productos`, `ontologia`, `informes`, `cribado`, `validacion`, `evidencia`, `cobro`, installing `investigacion` as a local Python package.
2. **Enforce Level-3 tenant isolation:**
   - Every Level-3 model includes a non-null `empresa` FK and uses a tenant-scoped QuerySet manager (plus Postgres RLS where practical).
   - Add an automated pytest suite verifying that Company B cannot read, search, vector-match, or export any record belonging to Company A.
3. **Implement `cuentas`:**
   - Company signup + DatosCol approval queue (**Cuentas** view).
   - Multi-user invites per company (equal permissions).
   - Transactional email dispatcher with delivery/bounce logging.
   - **Cancellation & Retention lifecycle** ([plan-desarrollo.md §3.5](./plan-desarrollo.md#35-cuentas-permisos-y-cancelación)): 30-day read-only export window, automatic portal lock after day 30, 12-month private retention, and early/scheduled purge job that sends any already-known invalidation notices before erasing company/contact links.

### Step 2.3 — Dynamic Ontology, Structured Acervo & *Taller de ontología* (v1)
1. Implement all Tier B (*acervo*) and Tier C (*ontology*) Django models + migrations.
2. Implement **pgvector semantic search** strictly over approved Level-2 concepts and synonyms (plus local cached EBI OLS entries), with a management command to regenerate all embeddings cleanly if the embedding model changes ([ontologia.md §6.5](./ontologia.md#65-búsqueda-por-significado-y-fuentes-externas)).
3. Implement **Ontology Governance Engine** ([ontologia.md §6–§7](./ontologia.md#6-cómo-crece-la-ontología)):
   - All manual edits and agent proposals enter a draft `VersionOntologia` (never mutating the active version).
   - Retire-not-delete enforcement so historical reports remain intact.
   - Proposal recurrence counter auto-flagging priority at **3 appearances across 2 distinct products** ([ontologia.md §6.3](./ontologia.md#63-promoción-por-recurrencia)), keeping originating client context strictly under tenant access ([ontologia.md §6.7](./ontologia.md#67-qué-no-cruza-entre-clientes)).
   - Impact analyzer (counts affected assertions/products) + automated **Competency Questions** runner blocking certification on regression.
   - **Two-tier certification guard:** 1 DatosCol reviewer for routine changes; mandatory 2nd reviewer sign-off for `Diana`, `ControlRedocking`, and `NormaAplicable`/INVIMA.
4. Build the HTMX **Taller de ontología (v1 — no Cytoscape graph yet):**
   - Hierarchy tree view, Concept detail card (Spanish primary + English canonical synonym + optional external IDs), Proposals queue, Contradictions queue, Version diff view, and Competency Question runner.
5. Seed v1.0 ontology & initial *acervo* from Deliverable #2 and verify 100% competency question pass rate.

---

## Phase 3: First Vertical Slice — Product Onboarding to Published Diagnosis & Telemetry (Deliverable #7a)

**Goal:** Deliver a complete, end-to-end usable product from company registration through reviewed *Diagnóstico* and live Metabase OSS dashboards.

### Step 3.1 — Client Portal Shell & Product Entry (`productos`)
- Build the HTMX navigation shell with free movement across sections and dimmed/locked indicators matching the exact unlock rules and messages in [plan-desarrollo.md §3.1](./plan-desarrollo.md#31-navegación-y-secciones-bloqueadas).
- Implement **Portafolio** (active products per period, status badges), **Expediente del producto** (objective, active version, pending data, open questions), and **Fórmula y proceso** (editable `borrador` with ingredients, optional quantities, ordered process steps, maquila toggles, and missing parameters).

### Step 3.2 — Context-Checked Maquila Estimation ([plan-desarrollo.md §3.4](./plan-desarrollo.md#34-datos-de-maquila-ausentes))
- When a maquila step has a missing parameter on a `borrador`:
  1. Check approved `ParametroRango` records for valid source + matching product category, stage, and equipment.
  2. If a decisive condition (e.g., equipment type) is missing, prompt the owner to provide it first.
  3. If matched, offer the range immediately with source, unit, and `estimado` badge.
  4. If unmatched or uncertain, create a draft-scoped `EjecucionAnalisis` → enqueue `investigacion` → route to DatosCol review before showing to the owner.
  5. Owner accepts (retaining `estimado` + certainty cap `< confirmada`) or enters a sourced value.

### Step 3.3 — Version Freezing, Resumable Diagnosis Pipeline & Dependency-Aware Reuse (`informes`)
- Implement **Solicitar análisis** with explicit confirmation of inputs and approximations:
  - Freezes `Version` idempotently (duplicate clicks return the active `EjecucionAnalisis`).
  - Tags evaluation/demo runs cleanly (`origen = cliente | evaluacion | demo`) per [telemetria.md §2](./telemetria.md#2-qué-habría-que-guardar).
- Implement **derived-version dependency evaluation** ([plan-desarrollo.md §3.3](./plan-desarrollo.md#33-versiones)):
  - For each published conclusion from the parent version, check whether its dependent ingredients, quantities, operations, parameters, and sources remain valid and comparable.
  - Mark valid conclusions reusable (preserving lineage to source assertion & revision); reopen affected or uncertain conclusions and all dependent conclusions for fresh execution.
- Connect the Postgres worker to `investigacion`:
  - Persist `PasoInvestigacion` checkpoints (inputs, outputs, model/prompt/ontology version, cost, duration).
  - Persist `ResolucionElemento` records per diagnosis (`operacion`, `compuesto`, `referencia` → `acervo | nuevo | mixto | pendiente`), including 0-agent *acervo* lookups.
  - On failure, mark `EjecucionAnalisis` as `fallida`, surface step + cause to DatosCol with a **"Reanudar desde último paso válido"** button, and show a calm *"Requiere atención"* status to the owner.

### Step 3.4 — DatosCol *Cola de revisión* & Post-Publication Invalidation Engine
- Build the HTMX **Cola de revisión**:
  - Trigger in-app + email alerts when a `RevisionInforme` enters the queue.
  - Display each `Aseveracion` alongside its provenance, inherited certainty, 3 review-layer controls (`bibliografica`, `estructural`, `mecanistica`), verified citation + exact passage/table location, and any agent ontology proposals (decoupled from report approval).
  - Include an editable active-work timer / quick duration shortcuts on submit ([telemetria.md §2](./telemetria.md#2-qué-habría-que-guardar)).
  - Support reviewer actions: inline editorial edit (logged reason, categorized separately from scientific corrections), return specific step for re-execution, discard claim, and mandatory review of dependent conclusions whenever evidence or certainty changes.
  - On **Publicar**: record reviewer, timestamp, ontology version; notify owner in-app + by email.
- Build the **Invalidation Engine** ([plan-desarrollo.md §3.2](./plan-desarrollo.md#32-la-ia-y-la-compuerta-de-revisión), [§3.5](./plan-desarrollo.md#35-cuentas-permisos-y-cancelación), [ontologia.md §6.4](./ontologia.md#64-versionado-y-reevaluación)):
  - When a source, target, or assertion is invalidated, traverse all affected revisions *including derived versions that reused the assertion*.
  - Mark historical revisions, immediately lock download of affected distributor PDFs, dispatch portal + email notices according to account state (active / 30d export / 12m closed retention), log owner receipt confirmations or pending manual follow-ups (including email bounces), and handle post-deletion limits cleanly.

### Step 3.5 — Telemetry Views & Metabase OSS Integration ([telemetria.md](./telemetria.md))
- Record lightweight posterior-use milestones (first owner view of a published revision, first decision registered, first successful PDF download).
- Create dedicated read-only PostgreSQL schema (`analytics.*`) with SQL views implementing all 6 KPIs in [telemetria.md §1](./telemetria.md#1-qué-decisiones-permitiría-tomar):
  1. 30-day onboarding-to-diagnosis funnel (complete cohorts only).
  2. Median turnaround time + open-queue backlog & review wait time.
  3. Unit cost per approved diagnosis (including failed/abandoned attempts and valued reviewer minutes in common currency).
  4. Scientific vs. editorial correction/return rate by category.
  5. 30-day post-publication view/decision rate and separate PDF first-download rate.
  6. Three-series **acervo reuse rate** (`operaciones`, `compuestos`, `referencias` with `acervo / nuevo / mixto / pendiente` breakdowns anchored to request-time *acervo*).
- Enforce exclusion of `evaluacion`/`demo` from client metrics, zero-denominator guards, and k-anonymity minimum group thresholds inside the views.
- Connect **Metabase OSS** exclusively to `analytics.*` using a read-only Postgres user with zero permissions on private client tables.

### Step 3.6 — Vertical Slice Acceptance Gate ([plan-desarrollo.md §5 & §5.1](./plan-desarrollo.md#5-orden-de-trabajo-propuesto))
Verify every acceptance test passes before starting Phase 4:
- [ ] **First real case** end-to-end diagnosis: every claim is backed by a verified source whose passage the reviewer confirms.
- [ ] **Second product** with a different profile completes its end-to-end diagnosis.
- [ ] A new operation is added via *Taller de ontología* with zero code changes and its diagnosis is published.
- [ ] **Cross-tenant test:** Company B uses a newly certified concept without recovering any private data from Company A via search, proposals, vectors, or exports.
- [ ] **Resilience tests:** Simulated agent failure + checkpoint resume; reviewer step return; post-publication invalidation at 15 days, 45 days, and post-early-deletion.
- [ ] **Egress audit:** Automated test asserting zero identifiers, full ratios, or cumulative full sequences exit to NaN.builders.
- [ ] **Telemetry verification:** Metabase views match hand-calculated paper examples for unit cost and 3-series *acervo* reuse.

---

## Phase 4: Full Scientific & Commercial Loop (Deliverable #7b)

**Goal:** Complete Steps 3 through 9 of the client journey—composition, improvements, attributes, decisions, docking handoff, lab validation, distributor PDFs, and version comparison.

### Step 4.1 — *Composición* & *Mejoras* (`informes`)
- **Composición:** Unlock request when ingredient quantities exist. Run deterministic quantity × transformation calculations on Hetzner; trigger bounded `investigacion` sub-queries only for process-dependent assumptions; propagate provenance and certainty inheritance; route through *Cola de revisión*.
- **Mejoras:** Unlock when *Diagnóstico* is published. Generate improvement options ranked by explicit relevance criteria (expected benefit, risk, verification method), keeping plant-specific prioritization on Hetzner per [plan-desarrollo.md §3.10](./plan-desarrollo.md#310-confidencialidad-ontología-interna-y-política-de-inferencia).

### Step 4.2 — *Atributos y declaraciones* & *Decisiones*
- **Atributos y declaraciones:** Unlock when *Composición* is published. Apply deterministic *acervo* and INVIMA rules to generate candidate attributes and regulatory declarations; run bounded mechanistic hypothesis queries where needed; display per-candidate requirements (docking, lab assay, regulatory referral to DatosCol partners) so compositional candidates proceed independently of pending docking ([plan-desarrollo.md §3.8](./plan-desarrollo.md#38-cribado-molecular)).
- **Decisiones:** Unlock once at least one improvement or candidate attribute exists. Support registering investment decisions with the range rule, including explicitly initiating a **solicitud de cribado** or a **lab assay request**.

### Step 4.3 — *Mesa de cribado* (`cribado`)
- Queue owner-initiated docking requests keyed by `(candidato, version_congelada)`.
- **Export package:** Generate downloadable archive with `manifest.json`, verified ligands, target PDBs, search boxes, and Vina 1.2.7 / `vinardo` parameters (zero external cluster credentials stored).
- **Import results:** Validate `package_id`, `version_id`, schema, and checksum; enforce idempotency on re-import; create `ParCribado` records and automatically apply `ControlRedocking` 3-value verdict limits to downstream claim certainty.

### Step 4.4 — *Validación* & *Mesa de laboratorios* (`validacion`)
- Unlock client **Validación** view when a decision requests a lab assay.
- DatosCol **Mesa de laboratorios:** register selected lab (billing remains direct between lab and client per [plan-desarrollo.md §3.7](./plan-desarrollo.md#37-laboratorios-y-firma-regulatoria)), track `Muestra` / `Lote` / `Version`, upload lab PDFs, extract/enter `ResultadoAnalitico` (`procedencia = medida`), and trigger claim certainty updates into review.

### Step 4.5 — *Ficha de evidencia* PDF (`evidencia`, WeasyPrint)
- Add client branding settings (logo, primary color) scoped to `Empresa`.
- Build WeasyPrint HTML/CSS templates enforcing [plan-desarrollo.md §3.11](./plan-desarrollo.md#311-contenido-de-la-ficha-para-distribuidores):
  - Every claim block renders **provenance**, **certainty**, and **applicable conditions** together (e.g., *«Contenido estimado a partir de bibliografía. Certeza probable. Análisis del lote pendiente»*).
  - Mandatory legends are locked in the template and cannot be hidden by client branding.
  - Discarded assertions are automatically excluded; footer/header stamps product version, approved revision ID, and date.
- Require explicit DatosCol approval of distributor-facing text in *Cola de revisión* before unlocking download; disable download instantly on invalidation; record first successful download event for telemetry.

### Step 4.6 — *Versiones* Comparison UI
- Side-by-side comparison across any two product versions: changed ingredients/quantities, modified process steps, reused vs. reopened conclusions (with lineage links), and published revisions history.

---

## Phase 5: Billing, Hardening & Production Launch

**Goal:** Enable self-serve Colombian payments and verify operational readiness for CREYENTES onboarding.

### Step 5.1 — Wompi Integration (`cobro`)
- Integrate **Wompi** payment widget/checkout and verified, idempotent webhook processing.
- Implement **CREYENTES** plan ($500.000 COP one-time payment → 1 active product for 6 months) and recurring monthly company subscriptions with tiered pricing per active product (each parallel variety counts as a distinct product per [plan-desarrollo.md §3.9](./plan-desarrollo.md#39-alcance-inicial)).
- Connect subscription cancellation/expiration events directly to the 30-day export + 12-month retention state machine from Step 2.2.

### Step 5.2 — Security, Reliability & Operational Hardening
- Run end-to-end security checklist: tenant isolation tests, RBAC tests (including 2-reviewer ontology rules), CSRF/HTMX auth checks, file upload validation (docking results, lab PDFs, client logos), and egress redaction tests.
- Execute a full **backup-and-restore drill** on Hetzner PostgreSQL.
- Set up alerting for worker queue stalls, NaN.builders API errors, email delivery bounces, and disk/memory thresholds.
- Prepare DatosCol reviewer SOPs (handling escalations from §3.10, manual follow-up on bounced invalidation emails, and monthly Metabase review).

---

## Post-v1 Roadmap (Explicitly Deferred)

- **Cytoscape.js Graph Explorer** in *Taller de ontología* ([ontologia.md §7.4](./ontologia.md#74-tecnología)) once concept volume justifies visual graph exploration.
- **OWL / SKOS export** or **LinkML** schema generation only when a concrete external consumer or formal reasoner is needed.
- **Private GPU inference migration** if volume, latency, or client compliance requirements justify moving off the NaN.builders gateway onto self-hosted models.
