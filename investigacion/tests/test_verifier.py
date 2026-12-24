import unittest

import httpx
import respx

from investigacion.verifier import CitationClaim, CitationVerifier


CROSSREF_URL = "https://api.crossref.org/works"
EUTILITIES_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
EUROPE_PMC_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
DOI = "10.1000/kefir"
PMID = "12345678"
CROSSREF_MESSAGE = {
    "title": ["Authoritative kefir study"],
    "author": [
        {"given": "Ada", "family": "Lovelace"},
        {"given": "Grace", "family": "Hopper"},
    ],
    "published": {"date-parts": [[2023, 4, 1]]},
    "container-title": ["Journal of Fermentation"],
    "DOI": DOI,
    "URL": f"https://doi.org/{DOI}",
    "abstract": "Authoritative supporting passage.",
}
PUBMED_SUMMARY = {
    "result": {
        "uids": [PMID],
        PMID: {
            "title": "PubMed kefir study",
            "authors": [{"name": "Lovelace A"}],
            "pubdate": "2021 Jan 2",
            "fulljournalname": "PubMed Journal",
            "articleids": [
                {"idtype": "pubmed", "value": PMID},
                {"idtype": "doi", "value": "10.1000/pubmed"},
            ],
        },
    }
}


class CitationVerifierTests(unittest.TestCase):
    @respx.mock
    def test_matching_doi_is_verified_with_authoritative_citation(self) -> None:
        route = respx.get(f"{CROSSREF_URL}/10.1000%2Fkefir").mock(
            return_value=httpx.Response(200, json={"message": CROSSREF_MESSAGE})
        )
        claim = CitationClaim(
            doi=DOI,
            title="authoritative kefir study",
            authors=["Ada Lovelace", "Grace Hopper"],
        )

        result = CitationVerifier().verify(claim)

        self.assertEqual(result.status, "verified")
        self.assertEqual(result.differences, [])
        citation = result.canonical
        self.assertIsNotNone(citation)
        assert citation is not None
        self.assertEqual(citation.title, "Authoritative kefir study")
        self.assertEqual(citation.authors, ["Ada Lovelace", "Grace Hopper"])
        self.assertEqual(citation.year, 2023)
        self.assertEqual(citation.venue, "Journal of Fermentation")
        self.assertEqual(citation.doi, DOI)
        self.assertEqual(citation.source, "Crossref")
        self.assertEqual(citation.source_url, f"https://doi.org/{DOI}")
        self.assertIsNotNone(citation.retrieval_date)
        self.assertEqual(citation.supporting_passage, "Authoritative supporting passage.")
        self.assertTrue(route.called)

    @respx.mock
    def test_markup_in_authoritative_title_and_authors_does_not_cause_mismatch(self) -> None:
        message = {
            **CROSSREF_MESSAGE,
            "title": [
                "<i>Lactobacillus kefiranofaciens </i>WT-2B<sup>T</sup>"
            ],
            "author": [
                {"given": "<i>Ada</i>", "family": "Lovelace"},
                {"given": "Grace", "family": "<sup>Hopper</sup>"},
            ],
        }
        respx.get(f"{CROSSREF_URL}/10.1000%2Fkefir").mock(
            return_value=httpx.Response(200, json={"message": message})
        )

        result = CitationVerifier().verify(
            CitationClaim(
                doi=DOI,
                title="Lactobacillus kefiranofaciens WT-2BT",
                authors=["Ada Lovelace", "Grace Hopper"],
            )
        )

        self.assertEqual(result.status, "verified")
        self.assertEqual(result.differences, [])

    @respx.mock
    def test_doi_with_different_claimed_authors_is_mismatch_with_both_values(self) -> None:
        respx.get(f"{CROSSREF_URL}/10.1000%2Fkefir").mock(
            return_value=httpx.Response(200, json={"message": CROSSREF_MESSAGE})
        )
        claimed_authors = ["Fabricated Author"]

        result = CitationVerifier().verify(
            CitationClaim(doi=DOI, authors=claimed_authors)
        )

        self.assertEqual(result.status, "mismatch")
        self.assertEqual(len(result.differences), 1)
        difference = result.differences[0]
        self.assertEqual(difference.field, "authors")
        self.assertEqual(difference.claimed, claimed_authors)
        self.assertEqual(
            difference.authoritative, ["Ada Lovelace", "Grace Hopper"]
        )

    @respx.mock
    def test_doi_not_found_is_pending(self) -> None:
        respx.get(f"{CROSSREF_URL}/10.1000%2Fmissing").mock(
            return_value=httpx.Response(404, text="not found")
        )

        result = CitationVerifier().verify(CitationClaim(doi="10.1000/missing"))

        self.assertEqual(result.status, "pending")
        self.assertIsNone(result.canonical)
        self.assertEqual(result.differences, [])

    @respx.mock
    def test_resolver_permanent_error_is_pending_fail_closed(self) -> None:
        respx.get(f"{CROSSREF_URL}/10.1000%2Fkefir").mock(
            return_value=httpx.Response(400, text="permanent failure")
        )

        result = CitationVerifier().verify(
            CitationClaim(doi=DOI, title="Authoritative kefir study")
        )

        self.assertEqual(result.status, "pending")
        self.assertIsNone(result.canonical)

    @respx.mock
    def test_pmid_resolved_through_pubmed_is_verified(self) -> None:
        route = respx.get(f"{EUTILITIES_URL}/esummary.fcgi").mock(
            return_value=httpx.Response(200, json=PUBMED_SUMMARY)
        )

        result = CitationVerifier().verify(
            CitationClaim(pmid=PMID, title="PubMed kefir study")
        )

        self.assertEqual(result.status, "verified")
        citation = result.canonical
        self.assertIsNotNone(citation)
        assert citation is not None
        self.assertEqual(citation.title, "PubMed kefir study")
        self.assertEqual(citation.authors, ["Lovelace A"])
        self.assertEqual(citation.year, 2021)
        self.assertEqual(citation.venue, "PubMed Journal")
        self.assertEqual(citation.pmid, PMID)
        self.assertEqual(citation.doi, "10.1000/pubmed")
        self.assertEqual(citation.source, "PubMed")
        self.assertEqual(citation.source_url, f"https://pubmed.ncbi.nlm.nih.gov/{PMID}/")
        self.assertEqual(route.calls.last.request.url.params["id"], PMID)

    @respx.mock
    def test_europe_pmc_fallback_supplies_supporting_abstract(self) -> None:
        respx.get(f"{EUTILITIES_URL}/esummary.fcgi").mock(
            return_value=httpx.Response(404, text="not found")
        )
        route = respx.get(EUROPE_PMC_URL).mock(
            return_value=httpx.Response(
                200,
                json={
                    "resultList": {
                        "result": [
                            {
                                "id": PMID,
                                "source": "MED",
                                "pmid": PMID,
                                "title": "Europe PMC kefir study",
                                "authorList": {
                                    "author": [{"fullName": "Lovelace A"}]
                                },
                                "pubYear": "2022",
                                "journalInfo": {
                                    "journal": {"title": "Europe PMC Journal"}
                                },
                                "abstractText": "Europe PMC supporting abstract.",
                            }
                        ]
                    }
                },
            )
        )

        result = CitationVerifier().verify(CitationClaim(pmid=PMID))

        self.assertEqual(result.status, "verified")
        citation = result.canonical
        self.assertIsNotNone(citation)
        assert citation is not None
        self.assertEqual(citation.source, "Europe PMC")
        self.assertEqual(citation.venue, "Europe PMC Journal")
        self.assertEqual(citation.supporting_passage, "Europe PMC supporting abstract.")
        self.assertEqual(route.calls.last.request.url.params["query"], f"EXT_ID:{PMID}")

    def test_claim_without_identifier_is_pending(self) -> None:
        result = CitationVerifier().verify(
            CitationClaim(title="Unsupported claim", authors=["Nobody"])
        )

        self.assertEqual(result.status, "pending")
        self.assertIsNone(result.canonical)
        self.assertEqual(result.differences, [])

    @respx.mock
    def test_canonical_citation_never_uses_conflicting_claimed_text(self) -> None:
        respx.get(f"{CROSSREF_URL}/10.1000%2Fkefir").mock(
            return_value=httpx.Response(200, json={"message": CROSSREF_MESSAGE})
        )

        result = CitationVerifier().verify(
            CitationClaim(
                doi=DOI,
                title="Fabricated title",
                authors=["Fabricated Author"],
            )
        )

        self.assertEqual(result.status, "mismatch")
        citation = result.canonical
        self.assertIsNotNone(citation)
        assert citation is not None
        self.assertEqual(citation.title, "Authoritative kefir study")
        self.assertEqual(citation.authors, ["Ada Lovelace", "Grace Hopper"])
        self.assertNotEqual(citation.title, "Fabricated title")
        self.assertNotIn("Fabricated Author", citation.authors)
        differences = {
            difference.field: difference for difference in result.differences
        }
        self.assertEqual(differences["title"].claimed, "Fabricated title")
        self.assertEqual(differences["authors"].claimed, ["Fabricated Author"])


if __name__ == "__main__":
    unittest.main()
