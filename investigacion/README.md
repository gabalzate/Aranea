# investigacion

Django-independent clients for OpenAlex, Crossref, Europe PMC and PubMed.
Results use the Pydantic `AcademicResult` model. HTTP 429 and 5xx responses
are retried up to three times with exponential backoff; permanent failures
raise `AcademicSearchError`.

`get_settings()` reads `NAN_API_KEY`, `NAN_BASE_URL` and `OPENALEX_MAILTO`
from the environment, then from the project-root `.env`. Environment values
win. `Settings.has_nan_api_key` checks key presence; the key is excluded from
the settings representation and is never logged.

Run the deterministic suite without Django settings:

```sh
uv run python -m unittest discover -s investigacion -t . -v
```

Live API smoke tests are skipped by default. Opt in explicitly with:

```sh
INVESTIGACION_LIVE_TESTS=1 uv run python -m unittest investigacion.tests.test_live -v
```
