# Diagnóstico e informes

The diagnosis loop of the platform (plan Fase 3, `docs/plan-trabajo.md` §7):
freeze a product version, investigate each operation with the research
prototype, verify the citations, store the claims as assertions, and let
DatosCol review and publish them. Built in the `informes` Django app, reusing
the tenant isolation of `cuentas` and the `investigacion` package.

## Specs

- **S1** (source: `docs/plan-desarrollo.md` §3.2) DatosCol reviews every AI output before the owner sees it. The unit approved is a report revision with its assertions, sources, and the product and ontology versions used. A single DatosCol reviewer can correct and approve during CREYENTES, keeping the full audit history.
- **S2** (source: `docs/plan-desarrollo.md` §3.3) Requesting an analysis freezes the draft version idempotently; a duplicate request returns the existing execution. A retry uses the same frozen version.
- **S3** (source: `docs/ontologia.md` §3.1, §4) `EjecucionAnalisis`, `Aseveracion` and `RevisionInforme` follow the ontology. Every assertion carries provenance (`declarada`, `bibliografica`, `calculada`, `estimada`, `medida`) and certainty (`confirmada`, `probable`, `plausible`, `hipotesis`, `descartada`). An assertion cannot have more certainty than the least of those it depends on.
- **S4** (source: `docs/ontologia.md` §5) Each assertion records three review layers (`bibliografica`, `estructural`, `mecanistica`), each `pendiente`, `verificada`, `observada` or `no_aplica`.
- **S5** (source: `docs/plan-implementacion.md` Step 0.2) State machines: `EjecucionAnalisis` `pendiente → ejecutando → fallida | completada`; `RevisionInforme` `en_cola → en_revision → devuelta | publicada | sustituida | invalidada`.
- **S6** (source: `docs/plan-desarrollo.md` §4.2 #4, `cuentas/managers.py`) Every model carries a non-null `empresa` FK and uses `TenantManager`; company B cannot read or alter company A's records.
- **S7** (source: `docs/plan-desarrollo.md` §3.2) On publication, record who approved which revision and when; the owner is notified and can consult it. A failed execution surfaces the step and cause to DatosCol and a calm "requires attention" status to the owner.

## Tasks

| ID | Spec | Route | Commit |
| --- | --- | --- | --- |
| T1 | S3, S4, S5, S6 | Writer: `informes` models (EjecucionAnalisis, Aseveracion, RevisionInforme), migrations, tenant isolation, state enums and a certainty-inheritance helper; tests | done |
| T2 | S1, S2, S7 | Writer: diagnosis pipeline — freeze version, run the research runner per operation, verify citations, store assertions, create the revision en_cola; tests | done |
| T3 | S1, S4, S7 | Writer: DatosCol review queue — review each assertion with its source and passage, correct/return/approve, publish with audit; tests | done |
| T4 | S2 | Writer: derived-version reuse of conclusions whose dependencies remain valid; tests | done |

## Log

- **L1** (2026-12-23) Created during the owner's authorized autonomous session to build the diagnosis loop after the research prototype (Fase 1) was completed.
- **L2** (2026-12-23) T1 complete: the three tenant-scoped models with state transitions, review layers, certainty inheritance and superuser-only admin; 193 tests in the full suite.
- **L3** (2026-12-23) T2 complete: the diagnosis pipeline (idempotent freeze, per-operation research through the egress filter and verifier, assertions, revision en_cola, failure recording) and the `diagnosticar` command; 204 tests. Publication and the review UI are T3.
- **L4** (2026-12-23) T3 complete: the superuser-only review queue (three layers, corrections with audit, return, publication with reviewer/date), the owner trigger and status page, and the published-diagnosis view; 223 tests. Known gap: after freezing, the formula/process page (`productos.views._draft_version`) only renders `borrador` and returns 404 for the frozen version; a follow-up must show the current version read-only when frozen.
- **L5** (2026-12-23) The frozen-version page fix landed (read-only current version, guarded mutations). A real kefir diagnosis ran end to end through the pipeline (`diagnosticar 1 --empresa Test1`): execution 1 completada, the version frozen, 9 assertions all with verified citations (certeza probable), revision 1 en_cola awaiting DatosCol review. The first run failed only because the informes migrations were not yet applied to the development database; applying them fixed it.
- **L6** (2026-12-23) T4 complete: dependency-aware reuse (DependenciaAseveracion/ReutilizacionConclusion, dependency capture in the pipeline, evaluar_reutilizacion with transitive reopening); both §5.1 paper acceptance cases pass; 61 informes tests. The diagnosis feature (Fase 3) is complete.
