# Fase 4 · piezas concretas

The concrete pieces of plan Fase 4 (`docs/plan-trabajo.md` §8) that do not
depend on the ontology/acervo layer: version comparison, the screening table
(export/import), validation and the lab table, and the evidence PDF. The
composition, improvements and attributes pieces depend on the acervo and are
deferred until the ontology layer is built.

## Specs

- **S1** (source: `docs/plan-implementacion.md` Step 4.6) Side-by-side comparison across any two product versions: changed ingredients/quantities, modified process steps, and the published revisions history. (Reused-vs-reopened conclusion lineage is deferred to the derived-version reuse unit.)
- **S2** (source: `docs/plan-desarrollo.md` §3.8, Step 4.3) The screening table queues owner-initiated docking requests keyed by (candidate, frozen version); exports a bundle with `manifest.json` (package_id, solicitud_id, version_id, ontology_version_id, Vina/vinardo parameters, seeds, exhaustiveness) plus ligand SMILES/3D and target PDB/box specs; imports a validated CSV/JSON referencing package_id + version_id + per-pair scores + checksum, idempotent on re-import. No external cluster credentials are stored.
- **S3** (source: `docs/plan-desarrollo.md` §3.7, Step 4.4) Validation unlocks when a decision requests a lab assay. The lab table registers the chosen lab, tracks Muestra/Lote/Version, uploads lab PDFs, records ResultadoAnalitico (procedencia = medida), and triggers certainty updates into review. The lab bills the client directly.
- **S4** (source: `docs/plan-desarrollo.md` §3.11, Step 4.5) The evidence PDF (WeasyPrint) renders every claim block with provenance, certainty and applicable conditions together; mandatory legends are locked and cannot be hidden by client branding; discarded assertions are excluded; the footer stamps product version, approved revision id and date. Download requires DatosCol approval of the distributor-facing text and is disabled on invalidation.
- **S5** (source: `cuentas/managers.py`) Every client model carries a non-null `empresa` FK and uses `TenantManager`; company B cannot read or alter company A's records.

## Tasks

| ID | Spec | Route | Commit |
| --- | --- | --- | --- |
| T1 | S1, S5 | Writer: version comparison UI (two versions side by side: ingredients/quantities, process steps, published revisions history); tests | done |
| T2 | S2, S5 | Writer: screening table — SolicitudCribado/ParCribado models, export bundle with manifest, idempotent import with checksum; tests | done |
| T3 | S3, S5 | Writer: validation and lab table — Laboratorio/Muestra/ResultadoAnalitico models, lab PDF upload, measured results into review; tests | done |
| T4 | S4, S5 | Writer: evidence PDF with WeasyPrint, locked legends, approval gate and invalidation lock; tests | done |

## Log

- **L1** (2026-12-23) Created during the owner's authorized autonomous session. Composición, mejoras and atributos/declaraciones are deferred until the ontology/acervo layer (needs pgvector); derived-version conclusion reuse is deferred to its own unit.
- **L2** (2026-12-23) T1 complete: tenant-scoped version comparison with deterministic ingredient/process diffs and published-revision history; 238 tests.
- **L3** (2026-12-23) T4 complete: the evidence PDF app (WeasyPrint renders on this machine), tenant-scoped FichaEvidencia with approval/invalidation, locked legends, footer stamps, discarded-assertion exclusion and gated download; 251 tests.
- **L4** (2026-12-23) T2 complete: the cribado app (tenant-scoped SolicitudCribado/ParCribado on frozen versions, ZIP export with manifest, checksummed idempotent CSV/JSON import, export/import commands); 265 tests. ontology_version_id is null in the manifest until the ontology layer; candidates are simple text labels until the attributes app.
- **L5** (2026-12-23) T3 complete: the validacion app (lab registry, tenant-scoped Muestra/ResultadoAnalitico, validated PDF upload, measured claims into review with confirmada certainty, owner pages); 279 tests. The Decision-triggered assay request is deferred; muestras are created directly.
