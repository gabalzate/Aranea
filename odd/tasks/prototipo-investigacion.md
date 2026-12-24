# Prototipo de investigación

ARANEA searches the scientific literature and verifies citations, so the owner
only declares what they do and the platform fills the knowledge gaps. This is
the bounded prototype of plan Fase 1 (`docs/plan-trabajo.md` §5), built as a
Python package independent of Django.

## Specs

- **S1** (source: user, 2026-12-23) «ARANEA debe buscar en la literatura científica y llenar esos vacíos de conocimiento». The owner declares ingredients, quantities and process steps in their own words; the platform investigates what happens and why.
- **S2** (source: user, 2026-12-23) «DatosCol no es experto. Solo revisa y valida». No expert diagnosis is written in advance; the reference is the literature the platform finds, and each claim must be backed by a verified source.
- **S3** (source: `docs/plan-desarrollo.md` §4.2 #2) Citation verification is not AI: every DOI is resolved via Crossref and every PMID via PubMed/Europe PMC; the canonical citation is reconstructed only from authoritative metadata, never from model text. A citation that cannot be resolved marks the claim pending or drops it (fail-closed). In the MANATA pilot there were fabricated DOIs and authors.
- **S4** (source: `docs/plan-desarrollo.md` §4.2 #1) Own search tools, not a provider's built-in search: the open academic indices (OpenAlex, Europe PMC, Crossref, PubMed). Web search is pluggable; no Tavily key is available, so the academic indices are the primary sources.
- **S5** (source: `docs/plan-desarrollo.md` §4.2 #4) The agent code does not touch the database: an independent Python package with zero Django imports; Django hands it the authorized context and stores the result.
- **S6** (source: `docs/plan-desarrollo.md` §4.1, §3.10) Inference goes through the NaN.builders OpenAI-compatible API by configuration; the key is read from `.env` or the environment and never logged. Only de-identified scientific terms leave the server.
- **S7** (source: `docs/plan-desarrollo.md` §4.2 #3) A run is split into saved, resumable steps (plan, search, synthesis, verification); each attempt keeps its inputs, outputs, model and prompt version, duration and cost.

## Tasks

| ID | Spec | Route | Commit |
| --- | --- | --- | --- |
| T1 | S4, S5, S6 | Writer: `investigacion` package skeleton, config loader (NaN key from `.env`/env, never logged), and the academic search clients (OpenAlex, Crossref, Europe PMC, PubMed) returning structured metadata, with rate-limit backoff; tests | e90ee2f |
| T2 | S3 | Writer: deterministic citation verifier (resolve DOI/PMID against the authoritative source, reconstruct the canonical citation, attach the supporting passage, fail-closed); tests | b204c3e |
| T3 | S6 | Writer: egress filter (de-identification rules and cumulative per-task tracking) with tests; pure logic, no LLM | 1d5b0f0 |
| T4 | S6 | Writer: Pydantic AI agent wired to NaN by configuration with the academic search tools and structured output; mocked-model tests plus an opt-in live smoke | 95b8494 |
| T5 | S7 | Writer: resumable step runner (plan, search, synthesis, verification) with saved checkpoints and the claim/citation orchestration; tests | done |
| T6 | S1, S2 | Parent + DatosCol: run the prototype on the kefir case and compare the claims against their verified sources | demo run done; report in docs/casos/kefir-resultado-investigacion.md |

## Log

- **L1** (2026-12-23) User: «para eso aranea debe buscar en la literatura científica y llenar esos vacios de conocimiento» and «datoscol no es experto. SOlo revisa y valida».
- **L2** (2026-12-23) The NaN API key is set in `.env` and verified usable (HTTP 200, 27 models). The key is read by the application at runtime, never inspected or logged by the agent. No Tavily key is available; the free academic indices are the primary search sources.
- **L3** (2026-12-23) T1 complete (commit e90ee2f): package skeleton, secret-safe config, and the four academic search clients; 21 package tests pass and the Django suite is unaffected. A leftover `test_aranea` database from a timed-out run was dropped (a disposable test artifact, not the development database).
- **L4** (2026-12-23) T2 complete (commit b204c3e): deterministic fail-closed citation verifier; 29 package tests pass. T3 was split into the egress filter (T3) and the agent plus resumable runner (T4); the kefir run is T5.
- **L5** (2026-12-23) T3 complete (commit 1d5b0f0): egress filter with de-identification, full recipe/process blocking, cumulative per-task tracking and internal-review escalation; 41 package tests pass. The agent work was split again: T4 is the Pydantic AI agent wired to NaN, T5 the resumable runner and claim orchestration, T6 the kefir run.
- **L6** (2026-12-23) T4 complete (commit 95b8494): Pydantic AI agent wired to NaN (default model qwen4-max), the four search tools, structured research result; the guarded live smoke passed against NaN. 47 package tests. Next: a kefir demonstration run (T6) using the pipeline directly; the resumable runner (T5) follows.
- **L7** (2026-12-23) T6 demonstration run completed (3 questions, model qwen4-max via NaN): the egress filter allowed all three de-identified questions; the agent produced ~22 source-backed claims; the verifier returned 33 verified citations and 1 mismatch. The single mismatch is a formatting artifact (the Crossref title carries italic/superscript markup that differs from the model's plain-text claim), not a fabricated identifier; fail-closed correctly flagged it for review. Follow-up: strip source-title markup before comparison to reduce false mismatches. Report: `docs/casos/kefir-resultado-investigacion.md`.
- **L8** (2026-12-23) The owner authorized an autonomous work session of about 8 hours while away: «Sigue porfa, tienes varias horas para trabajar sin descanso, unas 8 horas que debo alejarme del laptop». Scope: continue the work plan (`docs/plan-trabajo.md`) with bounded, testable units. Deferred (need external inputs or the owner): Hetzner/Coolify provisioning, pgvector install (system admin), Wompi credentials, transactional-email provider, and the visual design.
- **L9** (2026-12-23) T5 complete: resumable runner (plan/busqueda/sintesis/verificacion checkpoints, resume from last valid step, input invalidation) and the verifier markup fix (the kefir false mismatch now resolves). 51 package tests. The research prototype (Fase 1) is complete; next is the diagnosis pipeline in the platform (informes).
