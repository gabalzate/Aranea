import unittest
from datetime import date
from unittest.mock import patch

import httpx
import respx

from investigacion.http import AcademicSearchError
from investigacion.openalex import OpenAlexClient


OPENALEX_URL = "https://api.openalex.org/works"
PAYLOAD = {
    "results": [
        {
            "id": "https://openalex.org/W123",
            "title": "Kefir fermentation",
            "publication_year": 2024,
            "doi": "https://doi.org/10.1000/kefir",
            "authorships": [
                {"author": {"display_name": "Ada Lovelace"}},
                {"author": {"display_name": "Grace Hopper"}},
            ],
            "abstract_inverted_index": {"Milk": [0], "ferments": [1]},
        }
    ]
}


class OpenAlexTests(unittest.TestCase):
    @respx.mock
    def test_parses_results_and_sends_mailto(self) -> None:
        route = respx.get(OPENALEX_URL).mock(return_value=httpx.Response(200, json=PAYLOAD))

        results = OpenAlexClient(mailto="research@example.org").search("kefir", limit=1)

        self.assertEqual(len(results), 1)
        result = results[0]
        self.assertEqual(result.title, "Kefir fermentation")
        self.assertEqual(result.authors, ["Ada Lovelace", "Grace Hopper"])
        self.assertEqual(result.year, 2024)
        self.assertEqual(result.doi, "10.1000/kefir")
        self.assertIsNone(result.pmid)
        self.assertEqual(result.abstract, "Milk ferments")
        self.assertEqual(result.source, "OpenAlex")
        self.assertEqual(result.source_url, "https://openalex.org/W123")
        self.assertIsInstance(result.retrieval_date, date)
        params = route.calls.last.request.url.params
        self.assertEqual(params["search"], "kefir")
        self.assertEqual(params["per-page"], "1")
        self.assertEqual(params["mailto"], "research@example.org")

    @respx.mock
    def test_retries_429_with_backoff_then_succeeds(self) -> None:
        route = respx.get(OPENALEX_URL).mock(
            side_effect=[httpx.Response(429), httpx.Response(200, json=PAYLOAD)]
        )

        with patch("investigacion.http.time.sleep") as sleep:
            results = OpenAlexClient(mailto="").search("kefir", limit=1)

        self.assertEqual(len(results), 1)
        self.assertEqual(route.call_count, 2)
        sleep.assert_called_once_with(0.5)

    @respx.mock
    def test_permanent_error_raises_typed_exception(self) -> None:
        respx.get(OPENALEX_URL).mock(return_value=httpx.Response(400, text="bad query"))

        with self.assertRaises(AcademicSearchError) as caught:
            OpenAlexClient(mailto="").search("kefir", limit=1)

        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(caught.exception.source, "OpenAlex")


if __name__ == "__main__":
    unittest.main()
