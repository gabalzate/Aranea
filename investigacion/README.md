# investigacion

Django-independent clients for OpenAlex, Crossref, Europe PMC and PubMed.
Results use the Pydantic `AcademicResult` model. HTTP 429 and 5xx responses
are retried up to three times with exponential backoff; permanent failures
raise `AcademicSearchError`.

`get_settings()` reads `NAN_API_KEY`, `NAN_BASE_URL`, `NAN_MODEL` and
`OPENALEX_MAILTO` from the environment, then from the project-root `.env`.
Environment values win. The NaN defaults are `https://api.nan.builders/v1`
and `qwen4-max`. `Settings.has_nan_api_key` checks key presence; the key is
excluded from the settings representation and is never logged.

`EgressFilter` enforces the confidentiality boundary before inference. It
allows general scientific terms, isolated operations, necessary intervals and
public publication identifiers; removes company, brand, product and supplier
names; and blocks complete recipe proportions or process sequences. Decisions
are `allow`, `redact`, `block` or `escalar_revision_interna`. Set
`OutboundPayload.requires_private_context` when no bounded public question can
answer the task. Populate its structured `recipe` and `process` fields whenever
those disclosures are proposed: the filter deliberately does not parse arbitrary
text as a general-purpose DLP engine.

The filter accumulates only allowed or redacted disclosures per `task_id`, and
blocks a later call that would complete the private recipe or process. Use
`reset(task_id)` to clear one task or `reset()` to clear all tracked tasks.

`CitationVerifier` deterministically verifies a `CitationClaim`. DOIs resolve
through Crossref; PMIDs resolve through PubMed with Europe PMC as a fallback.
The returned `AcademicResult` canonical citation contains only authoritative
title, authors, year, venue, identifiers, source, source URL, retrieval date and
any supporting abstract. Claimed text is never used to fill missing metadata.
Case, punctuation and whitespace are ignored when comparing titles and the full
ordered author list. Presentational HTML/JATS tags in authoritative titles and
author names are also ignored; the canonical citation retains the source text.
A resolved record with different claimed metadata returns
`mismatch` with both values in `differences`. Missing identifiers, not-found
responses and resolver failures return `pending`; only successful authoritative
resolution can return `verified`.

```python
from investigacion import CitationClaim, CitationVerifier

verification = CitationVerifier().verify(
    CitationClaim(doi="10.1000/example", title="Claimed title")
)
```

`run_research(question)` sends an already de-identified scientific question to
the configured NaN model through Pydantic AI. The caller must apply
`EgressFilter` first. The agent can search OpenAlex, Crossref, Europe PMC and
PubMed, and returns a `ResearchResult` containing a short summary, claims and
candidate citations. Candidate citations are not authoritative: verify them
with `CitationVerifier` before treating them as evidence.

```python
from investigacion import run_research

result = run_research("What mechanisms contribute to kefir fermentation?")
```

`ResearchRunner` splits a run into `plan`, `busqueda`, `sintesis` and
`verificacion`. It writes one Pydantic-serialized JSON checkpoint per step under
`<checkpoint_dir>/<task_id>/`, including inputs, outputs, model and prompt
versions, timestamps, duration and token usage when available. Failed steps
record their cause. A later `run()` with the same task id skips completed steps
whose inputs and prompt version are unchanged; failed, incomplete and
input-invalidated steps run again, with downstream steps invalidated in order.
The caller must apply `EgressFilter` to the original question before inference.

```python
from investigacion import ResearchRunner

runner = ResearchRunner()
result = runner.run(
    "research-task-1",
    "What mechanisms contribute to kefir fermentation?",
    "/path/to/checkpoints",
)
```

Run the deterministic suite without Django settings:

```sh
uv run python -m unittest discover -s investigacion -t . -v
```

Live API smoke tests are skipped by default. Opt in explicitly with:

```sh
INVESTIGACION_LIVE_TESTS=1 uv run python -m unittest investigacion.tests.test_live -v
```
