import os
import unittest

from investigacion.config import get_settings
from investigacion.crossref import CrossrefClient
from investigacion.europe_pmc import EuropePMCClient
from investigacion.models import AcademicResult
from investigacion.openalex import OpenAlexClient
from investigacion.pubmed import PubMedClient
from investigacion.research import ResearchResult, run_research


LIVE_TESTS = os.environ.get("INVESTIGACION_LIVE_TESTS") == "1"
live = unittest.skipUnless(LIVE_TESTS, "set INVESTIGACION_LIVE_TESTS=1 to access live APIs")
nan_live = unittest.skipUnless(
    LIVE_TESTS and get_settings().has_nan_api_key,
    "set INVESTIGACION_LIVE_TESTS=1 and configure NAN_API_KEY to access NaN",
)


class LiveSmokeTests(unittest.TestCase):
    def assert_results(self, results: list[AcademicResult]) -> None:
        self.assertIsInstance(results, list)
        for result in results:
            self.assertIsInstance(result, AcademicResult)
            self.assertTrue(result.title)
            self.assertTrue(result.source_url)

    @live
    def test_openalex_live(self) -> None:
        self.assert_results(OpenAlexClient().search("kefir", limit=1))

    @live
    def test_crossref_live(self) -> None:
        self.assert_results(CrossrefClient().search("kefir", limit=1))

    @live
    def test_europe_pmc_live(self) -> None:
        self.assert_results(EuropePMCClient().search("kefir", limit=1))

    @live
    def test_pubmed_live(self) -> None:
        self.assert_results(PubMedClient().search("kefir", limit=1))

    @nan_live
    def test_nan_research_live(self) -> None:
        result = run_research(
            "In one sentence, what is kefir? Return a summary and no claims."
        )

        self.assertIsInstance(result, ResearchResult)
        self.assertTrue(result.summary.strip())
        self.assertIsInstance(result.claims, list)


if __name__ == "__main__":
    unittest.main()
