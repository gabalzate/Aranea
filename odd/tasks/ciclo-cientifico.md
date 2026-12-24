# Ciclo científico: composición, mejoras, atributos y decisiones

The scientific decision loop of plan Fase 4 (`docs/plan-trabajo.md` §8, steps
4.1–4.2), now unblocked by the ontology/acervo layer. Composition estimates the
finished product; improvements propose changes; attributes and declarations
gather evidence; decisions register investment and trigger screening or assays.

## Specs

- **S1** (source: `docs/plan-implementacion.md` Step 4.1, `docs/plan-desarrollo.md` §3.10) Composition unlocks when ingredient quantities exist. Run deterministic quantity × transformation calculations on the server; trigger bounded research sub-queries only for process-dependent assumptions; propagate provenance and certainty inheritance; route through the review queue.
- **S2** (source: `docs/ontologia.md` §3.4) `OpcionMejora`: descripción, beneficio esperado, riesgo, cómo se comprobaría. `AtributoCandidato`: nombre, interés comercial, plausibilidad, requisitos, soportes presentes y pendientes, costo de validación; each candidate has its own evidence path. `Declaracion`: texto, categoría, vía regulatoria, soportes, pendientes. `Hipotesis`: enunciado, estado, qué evidencia la cerraría. `Decision`: tipo, fecha, regla de rango, resultado.
- **S3** (source: `docs/plan-implementacion.md` Step 4.1) Improvements unlock when the diagnosis is published; options are ranked by explicit relevance criteria (expected benefit, risk, verification method); plant-specific prioritization stays on the server.
- **S4** (source: `docs/plan-implementacion.md` Step 4.2) Attributes unlock when composition is published; apply deterministic acervo and INVIMA rules to generate candidates and regulatory declarations; bounded mechanistic hypothesis queries where needed; each candidate shows its requirements (docking, lab assay, regulatory referral) so compositional candidates proceed independently of pending docking.
- **S5** (source: `docs/plan-implementacion.md` Step 4.2) Decisions unlock once at least one improvement or candidate attribute exists; register investment decisions with the range rule, including initiating a screening request or a lab assay request.
- **S6** (source: `cuentas/managers.py`) Every client model carries a non-null `empresa` FK and uses `TenantManager`; company B cannot read or alter company A's records.

## Tasks

| ID | Spec | Route | Commit |
| --- | --- | --- | --- |
| T1 | S1, S6 | Writer: composition engine (quantity carry-through with acervo transformations, provenance/certainty inheritance) storing results and assertions into review; tests | 35186cc |
| T2 | S3, S6 | Writer: OpcionMejora model and research-backed improvement options ranked by explicit criteria, into review; tests | 35186cc |
| T3 | S4, S6 | Writer: AtributoCandidato/Declaracion/Hipotesis models, candidate generation from acervo/norms with per-candidate evidence requirements, into review; tests | 35186cc |
| T4 | S5, S6 | Writer: Decision model with the range rule, triggering a screening request or lab assay; tests | 35186cc |

## Log

- **L1** (2026-12-23) Created during the owner's authorized autonomous session («Sigue por favor, luego haremos la revisión»). The ontology/acervo layer is built; this loop uses it. pgvector semantic search remains deferred.
- **L2** (2026-12-23) T1–T4 complete (commit 35186cc): the scientific decision loop — composition (quantity carry-through with acervo transformations, certainty inheritance), improvements (ranked research-backed options), attributes/declarations/hypotheses (norm-driven candidates with per-candidate evidence paths), and decisions (range rule, triggering screening or assays). All tenant-scoped and routed through review; 343 tests confirmed together, decisiones verified at app level.
