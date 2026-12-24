import unittest
from datetime import date
from unittest.mock import patch

import httpx
import respx

from investigacion.http import AcademicSearchError
from investigacion.pubmed import PubMedClient


EUTILITIES_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
SEARCH_URL = f"{EUTILITIES_URL}/esearch.fcgi"
SUMMARY_URL = f"{EUTILITIES_URL}/esummary.fcgi"
SEARCH_PAYLOAD = {"esearchresult": {"idlist": ["12345678"]}}
SUMMARY_PAYLOAD = {
    "result": {
        "uids": ["12345678"],
        "12345678": {
            "title": "Kefir in PubMed",
            "authors": [{"name": "Lovelace A"}],
            "pubdate": "2021 Jan 2",
            "articleids": [
                {"idtype": "pubmed", "value": "12345678"},
                {"idtype": "doi", "value": "10.1000/pubmed"},
            ],
        },
    }
}


class PubMedTests(unittest.TestCase):
    @respx.mock
    def test_searches_then_parses_summaries(self) -> None:
        search_route = respx.get(SEARCH_URL).mock(
            return_value=httpx.Response(200, json=SEARCH_PAYLOAD)
        )
        summary_route = respx.get(SUMMARY_URL).mock(
            return_value=httpx.Response(200, json=SUMMARY_PAYLOAD)
        )

        with patch("investigacion.pubmed.time.sleep") as sleep:
            results = PubMedClient().search("kefir", limit=1)

        self.assertEqual(len(results), 1)
        result = results[0]
        self.assertEqual(result.title, "Kefir in PubMed")
        self.assertEqual(result.authors, ["Lovelace A"])
        self.assertEqual(result.year, 2021)
        self.assertEqual(result.doi, "10.1000/pubmed")
        self.assertEqual(result.pmid, "12345678")
        self.assertIsNone(result.abstract)
        self.assertEqual(result.source, "PubMed")
        self.assertEqual(result.source_url, "https://pubmed.ncbi.nlm.nih.gov/12345678/")
        self.assertIsInstance(result.retrieval_date, date)
        self.assertEqual(search_route.calls.last.request.url.params["term"], "kefir")
        self.assertEqual(search_route.calls.last.request.url.params["retmax"], "1")
        self.assertEqual(summary_route.calls.last.request.url.params["id"], "12345678")
        sleep.assert_called_once_with(0.34)

    @respx.mock
    def test_retries_429_with_backoff_then_succeeds(self) -> None:
        route = respx.get(SEARCH_URL).mock(
            side_effect=[
                httpx.Response(429),
                httpx.Response(200, json={"esearchresult": {"idlist": []}}),
            ]
        )

        with patch("investigacion.http.time.sleep") as sleep:
            results = PubMedClient().search("kefir", limit=1)

        self.assertEqual(results, [])
        self.assertEqual(route.call_count, 2)
        sleep.assert_called_once_with(0.5)

    @respx.mock
    def test_permanent_error_raises_typed_exception(self) -> None:
        respx.get(SEARCH_URL).mock(return_value=httpx.Response(400, text="bad query"))

        with self.assertRaises(AcademicSearchError) as caught:
            PubMedClient().search("kefir", limit=1)

        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(caught.exception.source, "PubMed")


if __name__ == "__main__":
    unittest.main()
