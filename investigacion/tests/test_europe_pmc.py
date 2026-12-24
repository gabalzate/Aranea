import unittest
from datetime import date
from unittest.mock import patch

import httpx
import respx

from investigacion.europe_pmc import EuropePMCClient
from investigacion.http import AcademicSearchError


EUROPE_PMC_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
PAYLOAD = {
    "resultList": {
        "result": [
            {
                "id": "12345678",
                "source": "MED",
                "pmid": "12345678",
                "doi": "10.1000/europe-pmc",
                "title": "Kefir in Europe PMC",
                "authorList": {"author": [{"fullName": "Lovelace A"}]},
                "pubYear": "2022",
                "abstractText": "European kefir evidence.",
            }
        ]
    }
}


class EuropePMCTests(unittest.TestCase):
    @respx.mock
    def test_parses_results(self) -> None:
        route = respx.get(EUROPE_PMC_URL).mock(return_value=httpx.Response(200, json=PAYLOAD))

        results = EuropePMCClient().search("kefir", limit=1)

        self.assertEqual(len(results), 1)
        result = results[0]
        self.assertEqual(result.title, "Kefir in Europe PMC")
        self.assertEqual(result.authors, ["Lovelace A"])
        self.assertEqual(result.year, 2022)
        self.assertEqual(result.doi, "10.1000/europe-pmc")
        self.assertEqual(result.pmid, "12345678")
        self.assertEqual(result.abstract, "European kefir evidence.")
        self.assertEqual(result.source, "Europe PMC")
        self.assertEqual(result.source_url, "https://europepmc.org/article/MED/12345678")
        self.assertIsInstance(result.retrieval_date, date)
        params = route.calls.last.request.url.params
        self.assertEqual(params["query"], "kefir")
        self.assertEqual(params["format"], "json")
        self.assertEqual(params["pageSize"], "1")

    @respx.mock
    def test_retries_429_with_backoff_then_succeeds(self) -> None:
        route = respx.get(EUROPE_PMC_URL).mock(
            side_effect=[httpx.Response(429), httpx.Response(200, json=PAYLOAD)]
        )

        with patch("investigacion.http.time.sleep") as sleep:
            results = EuropePMCClient().search("kefir", limit=1)

        self.assertEqual(len(results), 1)
        self.assertEqual(route.call_count, 2)
        sleep.assert_called_once_with(0.5)

    @respx.mock
    def test_permanent_error_raises_typed_exception(self) -> None:
        respx.get(EUROPE_PMC_URL).mock(return_value=httpx.Response(400, text="bad query"))

        with self.assertRaises(AcademicSearchError) as caught:
            EuropePMCClient().search("kefir", limit=1)

        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(caught.exception.source, "Europe PMC")


if __name__ == "__main__":
    unittest.main()
