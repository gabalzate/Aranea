# Producción · worker, Metabase y trazabilidad

Three pre-production items the owner prioritized (2026-12-28): the async
research worker (Procrastinate), the Metabase connection (read-only analytics),
and ontology-version traceability on every report.

## Specs

- **S1** (source: `docs/plan-desarrollo.md` §4.2 #3, §6.2 #3) A background worker with resumable steps; the queue lives in PostgreSQL; recommended library Procrastinate (mature Postgres LISTEN/NOTIFY, locking, retries, clean Django integration). Requesting an analysis enqueues the work; the owner sees status without blocking.
- **S2** (source: `docs/telemetria.md` §3, `docs/plan-implementacion.md` Step 3.5) Metabase Open Source Edition (AGPLv3, self-hosted) reads ONLY read-only `analytics.*` SQL views via a dedicated read-only role with zero permissions on private client tables; the views implement the agreed indicators with evaluacion/demo exclusion, zero-denominator guards and the 3-company minimum.
- **S3** (source: `docs/ontologia.md` §6.4, `docs/plan-desarrollo.md` §3.2) Each report is anchored to the ontology version it was produced with; a delivered report is not rewritten. Each execution/revision records the active ontology version used; the report and the evidence sheet show it.

## Acceptance

- **Worker (S1):** requesting analysis returns immediately and creates an enqueued execution; a worker processes it to completada; a failure marks fallida and is resumable; duplicate requests do not duplicate; the owner sees the status.
- **Metabase (S2):** read-only `analytics.*` views exist; the read-only role cannot reach private tables; the indicators match the paper examples; a connection guide reproduces the dashboard (live validation on the server).
- **Traceability (S3):** each execution/revision records the active ontology version at run time; the report and ficha show it; a later ontology change does not alter already-issued reports.
- **Cross-cutting:** the full suite passes; tenant isolation holds; nothing private leaves toward the AI.

## Tasks

| ID | Spec | Route | Commit |
| --- | --- | --- | --- |
| T1 | S3 | Writer: ontology_version FK on EjecucionAnalisis (and revision), set at run time, shown in report/ficha; migration + tests | 69ca872 |
| T2 | S1 | Writer: Procrastinate integration, research tasks, enqueue on request, worker entrypoint; tests | 66de18b |
| T3 | S2 | Writer: read-only analytics SQL views + role + Metabase connection guide; tests | 6cbf7ef |

## Log

- **L1** (2026-12-28) Owner prioritized these three and asked for an acceptance plan. Metabase OSS confirmed AGPLv3 (open source, free to self-host).
- **L2** (2026-12-28) All three implemented and acceptance verified LIVE: (worker) an enqueued diagnosis was processed by a real Procrastinate worker to completada with 7 real-research assertions; (traceability) that execution recorded ontology version 1; (Metabase) the read-only role reads analytics.* and is denied on private tables. Test data cleaned. Full suite 468 tests pass. Live Metabase dashboard connection remains a server-side step.
