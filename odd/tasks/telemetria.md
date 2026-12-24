# Telemetría operativa

The agreed measurement of plan Fase 3 (`docs/plan-trabajo.md` §7, unit U3.5;
`docs/telemetria.md`). Read-only analytics over the operational records, plus
the posterior-use milestones. Parameters fixed on 2026-12-23: 30-day window,
COP 90,000/h reviewer rate, minimum 3 companies per breakdown, 12-month
operational retention, no limit for product aggregates, monthly review by
DatosCol administration.

## Specs

- **S1** (source: `docs/telemetria.md` §1) The six indicators: onboarding-to-diagnosis funnel; median turnaround + open-queue backlog + review wait; unit cost per approved diagnosis; scientific vs editorial correction/return rate; 30-day post-publication view/decision rate + PDF first-download rate; three-series acervo reuse rate.
- **S2** (source: `docs/telemetria.md` §2) Record posterior-use milestones (first owner view of a published revision, first decision registered, first successful PDF download) with type, date, internal reference and origin (cliente/evaluacion/demo).
- **S3** (source: `docs/telemetria.md` §1, §3) Exclude evaluacion/demo from client metrics; zero-denominator guards; minimum 3 companies per breakdown (k-anonymity); a small cohort is examined under each expediente's access.
- **S4** (source: `docs/telemetria.md` §3) Metabase reads only the read-only analytics views with a read-only role; private client tables are not exposed. (Metabase connection itself is deferred to the server phase.)

## Tasks

| ID | Spec | Route | Commit |
| --- | --- | --- | --- |
| T1 | S2, S3 | Writer: `telemetria` app — HitoUso milestone model and a recording service; tests | done |
| T2 | S1, S3, S4 | Writer: read-only analytics SQL views for the operational indicators (funnel, turnaround/backlog/review-wait, correction/return rate) over existing records, with evaluacion/demo exclusion, zero-denominator guards and the 3-company minimum; tests | done |

## Log

- **L1** (2026-12-23) Created during the owner's authorized autonomous session. The unit-cost indicator (needs attempt-cost and reviewer-minute tracking) and the acervo-reuse indicator (needs acervo resolution tracking) are deferred until that tracking exists; the operational indicators are built over the existing records. Metabase connection is deferred to the server phase.
- **L2** (2026-12-23) T1–T2 complete: HitoUso idempotent milestones and the read-only operational analytics (funnel, turnaround/queue/review-wait, correction/return rate) as an ORM service with evaluacion/demo exclusion, zero-denominator guards, the 3-company minimum and no private fields; 7 tests. The writer was interrupted by a laptop freeze after finishing the implementation; the work was verified complete and committed. Unit-cost and acervo-reuse remain deferred.
