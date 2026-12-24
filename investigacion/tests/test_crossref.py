import unittest
from datetime import date
from unittest.mock import patch

import httpx
import respx

from investigacion.crossref import CrossrefClient
from investigacion.http import AcademicSearchError


CROSSREF_URL = "https://api.crossref.org/works"
MESSAGE = {
    "title": ["Kefir: a fermented food"],
    "author": [{"given": "Ada", "family": "Lovelace"}],
    "published": {"date-parts": [[2023, 4, 1]]},
    "DOI": "10.1000/kefir",
    "URL": "https://doi.org/10.1000/kefir",
    "abstract": "A study of kefir.",
}


class CrossrefTests(unittest.TestCase):
    @respx.mock
    def test_parses_search_results(self) -> None:
        route = respx.get(CROSSREF_URL).mock(
            return_value=httpx.Response(200, json={"message": {"items": [MESSAGE]}})
        )

        results = CrossrefClient().search("kefir", limit=1)

        self.assertEqual(len(results), 1)
        result = results[0]
        self.assertEqual(result.title, "Kefir: a fermented food")
        self.assertEqual(result.authors, ["Ada Lovelace"])
        self.assertEqual(result.year, 2023)
        self.assertEqual(result.doi, "10.1000/kefir")
        self.assertIsNone(result.pmid)
        self.assertEqual(result.abstract, "A study of kefir.")
        self.assertEqual(result.source, "Crossref")
        self.assertEqual(result.source_url, "https://doi.org/10.1000/kefir")
        self.assertIsInstance(result.retrieval_date, date)
        self.assertEqual(route.calls.last.request.url.params["query"], "kefir")
        self.assertEqual(route.calls.last.request.url.params["rows"], "1")

    @respx.mock
    def test_resolves_one_doi(self) -> None:
        route = respx.get(f"{CROSSREF_URL}/10.1000%2Fkefir").mock(
            return_value=httpx.Response(200, json={"message": MESSAGE})
        )

        result = CrossrefClient().resolve("10.1000/kefir")

        self.assertEqual(result.doi, "10.1000/kefir")
        self.assertEqual(result.title, "Kefir: a fermented food")
        self.assertTrue(route.called)

    @respx.mock
    def test_retries_429_with_backoff_then_succeeds(self) -> None:
        route = respx.get(CROSSREF_URL).mock(
            side_effect=[
                httpx.Response(429),
                httpx.Response(200, json={"message": {"items": [MESSAGE]}}),
            ]
        )

        with patch("investigacion.http.time.sleep") as sleep:
            results = CrossrefClient().search("kefir", limit=1)

        self.assertEqual(len(results), 1)
        self.assertEqual(route.call_count, 2)
        sleep.assert_called_once_with(0.5)

    @respx.mock
    def test_permanent_error_raises_typed_exception(self) -> None:
        respx.get(CROSSREF_URL).mock(return_value=httpx.Response(404, text="not found"))

        with self.assertRaises(AcademicSearchError) as caught:
            CrossrefClient().search("missing", limit=1)

        self.assertEqual(caught.exception.status_code, 404)
        self.assertEqual(caught.exception.source, "Crossref")


if __name__ == "__main__":
    unittest.main()
