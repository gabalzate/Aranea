# Acervo y ontología dinámica

The learning engine of ARANEA (plan Fase 2, `docs/plan-trabajo.md` §6, units
U2.3–U2.6): the shared structured acervo and the dynamic ontology that grow
with each product. Level-2 data is shared and DatosCol-managed (NOT
tenant-scoped); client records (Level-3) link to it. Semantic search by
embedding is deferred until pgvector is installed; synonym/exact matching is
used for now.

## Specs

- **S1** (source: `docs/ontologia.md` §3.2, §3.3, §3.4) The structured acervo holds reusable, verified knowledge: `Compuesto`, `FamiliaCompuesto`, `Estructura3D`, `OrigenCompuesto`, `TransformacionCompuesto`, `Diana`, `EstructuraDiana`, `CajaBusqueda`, `ControlRedocking`, `MetodoCribado`, `MotivoExclusion`, `NormaAplicable`, `Referencia`, `ParametroRango`, `TipoOperacion`. Each record carries source, validity and applicability where the ontology names them.
- **S2** (source: `docs/ontologia.md` §2, §6.7) Level-2 acervo and ontology are shared and contain no client private data; they are managed by DatosCol, not tenant-scoped. The original proposal and its product context stay under the client's tenant access.
- **S3** (source: `docs/ontologia.md` §6.1–§6.4) The dynamic ontology: `VersionOntologia`, `Concepto` (Spanish primary name, English canonical synonym, optional external ids, status candidato/activo/retirado), `Sinonimo`, `Relacion`, `Propuesta`, `Contradiccion`, `PreguntaCompetencia`. Edits enter a draft version, never the active one; concepts are retired, not deleted; recurrence promotes a proposal at three appearances across two products.
- **S4** (source: `docs/ontologia.md` §7.3) Certification is differentiated: one reviewer for routine changes; a second reviewer for `Diana`/`ControlRedocking` and `NormaAplicable`. Before certifying, the candidate version must pass the competency questions.
- **S5** (source: `docs/ontologia.md` §6.5) Semantic search uses pgvector embeddings; deferred until pgvector is installed. For now, matching is by name and synonym.

## Tasks

| ID | Spec | Route | Commit |
| --- | --- | --- | --- |
| T1 | S1, S2 | Writer: `ontologia` app with the structured acervo models (shared, superuser-managed), migrations and tests | done |
| T2 | S3, S4 | Writer: dynamic ontology models and the governance engine (draft versions, retire-not-delete, recurrence, differentiated certification, competency-question gate); tests | 9b52fef |
| T3 | S3 | Writer: Taller de ontología UI (hierarchy, concept detail, proposals, contradictions, versions, competency questions); tests | c5eb5a8 |

## Log

- **L1** (2026-12-23) Created during the owner's authorized autonomous session. This layer unblocks composición, mejoras and atributos/declaraciones. pgvector semantic search is deferred (system install pending); name/synonym matching is used meanwhile.
- **L2** (2026-12-23) T1 complete: the 15 shared structured acervo models (no empresa FK, superuser-only admin), controlled vocabularies for redocking verdict and transformation type; 287 tests.
- **L3** (2026-12-23) T2 complete (9b52fef): dynamic ontology models and governance (draft-only edits, retire-not-delete, recurrence promotion, competency gate, differentiated certification); 300 tests. T3 complete (c5eb5a8): the superuser-only Taller de ontología UI (hierarchy, concept cards, proposals, contradictions, version diffs, competency runner); 36 ontology tests. The ontology layer (Fase 2 U2.3–U2.6) is built except pgvector semantic search (deferred).
