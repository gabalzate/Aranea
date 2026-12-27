import unittest

import httpx
import respx

from investigacion import resolver_pasaje


CROSSREF_URL = "https://api.crossref.org/works/10.1000%2Fkefir"
OPENALEX_URL = "https://api.openalex.org/works"
EUROPE_PMC_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
DOI = "10.1000/kefir"
TITLE = "Kefir fermentation: mechanisms"


def crossref_response(abstract=None):
    message = {"title": [TITLE], "DOI": DOI}
    if abstract is not None:
        message["abstract"] = abstract
    return httpx.Response(200, json={"message": message})


def mock_crossref(abstract=None):
    return respx.get(CROSSREF_URL).mock(return_value=crossref_response(abstract))


def mock_openalex(results):
    return respx.get(OPENALEX_URL).mock(
        return_value=httpx.Response(200, json={"results": results})
    )


def mock_europe_pmc(results):
    return respx.get(EUROPE_PMC_URL).mock(
        return_value=httpx.Response(
            200, json={"resultList": {"result": results}}
        )
    )


class PassageResolverTests(unittest.TestCase):
    @respx.mock
    def test_returns_crossref_abstract_when_present(self) -> None:
        mock_crossref("Crossref supporting passage.")
        openalex = mock_openalex([])
        europe_pmc = mock_europe_pmc([])

        passage = resolver_pasaje(doi=DOI, title=TITLE)

        self.assertEqual(passage, "Crossref supporting passage.")
        self.assertFalse(openalex.called)
        self.assertFalse(europe_pmc.called)

    @respx.mock
    def test_falls_back_to_openalex_work_with_matching_doi(self) -> None:
        mock_crossref()
        openalex = mock_openalex(
            [
                {
                    "title": TITLE,
                    "doi": "https://doi.org/10.1000/other",
                    "abstract_inverted_index": {"Wrong": [0], "work": [1]},
                },
                {
                    "title": TITLE,
                    "doi": f"https://doi.org/{DOI}",
                    "abstract_inverted_index": {
                        "OpenAlex": [0],
                        "supporting": [1],
                        "passage.": [2],
                    },
                },
            ]
        )
        europe_pmc = mock_europe_pmc([])

        passage = resolver_pasaje(doi=DOI, title=TITLE)

        self.assertEqual(passage, "OpenAlex supporting passage.")
        self.assertTrue(openalex.called)
        self.assertFalse(europe_pmc.called)

    @respx.mock
    def test_falls_back_to_europe_pmc_work_with_closely_matching_title(self) -> None:
        mock_crossref()
        mock_openalex([])
        europe_pmc = mock_europe_pmc(
            [
                {
                    "id": "12345678",
                    "source": "MED",
                    "title": "An unrelated fermentation study",
                    "abstractText": "Wrong passage.",
                },
                {
                    "id": "87654321",
                    "source": "MED",
                    "title": "Kefir fermentation—mechanisms",
                    "abstractText": "Europe PMC supporting passage.",
                },
            ]
        )

        passage = resolver_pasaje(doi=DOI, title=TITLE)

        self.assertEqual(passage, "Europe PMC supporting passage.")
        self.assertTrue(europe_pmc.called)

    @respx.mock
    def test_returns_empty_when_no_source_has_a_matching_passage(self) -> None:
        respx.get(CROSSREF_URL).mock(return_value=httpx.Response(404))
        mock_openalex([])
        mock_europe_pmc(
            [
                {
                    "id": "12345678",
                    "source": "MED",
                    "title": "An unrelated fermentation study",
                    "abstractText": "Wrong passage.",
                }
            ]
        )

        passage = resolver_pasaje(doi=DOI, title=TITLE)

        self.assertEqual(passage, "")

    @respx.mock
    def test_strips_jats_markup_and_decodes_entities(self) -> None:
        mock_crossref(
            "<jats:p>Fermentation &lt;activates&gt; "
            "<jats:italic>microorganisms</jats:italic> &amp; enzymes.</jats:p>"
        )

        passage = resolver_pasaje(doi=DOI, title=TITLE)

        self.assertEqual(
            passage, "Fermentation <activates> microorganisms & enzymes."
        )


if __name__ == "__main__":
    unittest.main()
