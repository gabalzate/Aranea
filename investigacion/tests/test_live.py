import os
import unittest

from investigacion.crossref import CrossrefClient
from investigacion.europe_pmc import EuropePMCClient
from investigacion.models import AcademicResult
from investigacion.openalex import OpenAlexClient
from investigacion.pubmed import PubMedClient


LIVE_TESTS = os.environ.get("INVESTIGACION_LIVE_TESTS") == "1"
live = unittest.skipUnless(LIVE_TESTS, "set INVESTIGACION_LIVE_TESTS=1 to access live APIs")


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


if __name__ == "__main__":
    unittest.main()
