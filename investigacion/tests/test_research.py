import os
import unittest
from datetime import date
from unittest.mock import patch

from pydantic_ai.messages import ModelResponse, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.models.test import TestModel

from investigacion.config import Settings
from investigacion.http import AcademicSearchError
from investigacion.models import AcademicResult


OUTPUT_ARGS = {
    "summary": "Kefir is a fermented milk drink.",
    "claims": [
        {
            "text": "Kefir contains a mixed microbial community.",
            "citations": [
                {
                    "title": "A candidate kefir study",
                    "doi": "10.1000/kefir",
                }
            ],
        }
    ],
}


class FakeSearchClient:
    def __init__(self, source: str) -> None:
        self.source = source
        self.calls: list[tuple[str, int]] = []

    def search(self, query: str, limit: int = 5) -> list[AcademicResult]:
        self.calls.append((query, limit))
        return [
            AcademicResult(
                title=f"{self.source} kefir study",
                source=self.source,
                source_url=f"https://example.org/{self.source}",
                retrieval_date=date(2026, 1, 1),
            )
        ]


def fake_clients():
    from investigacion.research import ResearchClients

    return ResearchClients(
        openalex=FakeSearchClient("OpenAlex"),
        crossref=FakeSearchClient("Crossref"),
        europe_pmc=FakeSearchClient("Europe PMC"),
        pubmed=FakeSearchClient("PubMed"),
    )


class ResearchAgentTests(unittest.TestCase):
    def setUp(self) -> None:
        environment = patch.dict(
            os.environ,
            {
                "PYDANTIC_AI_NO_BANNER": "1",
                "PYDANTIC_AI_NO_VERSION_CHECK": "1",
            },
        )
        environment.start()
        self.addCleanup(environment.stop)

    def test_run_research_returns_the_structured_result(self) -> None:
        from investigacion.research import ResearchResult, run_research

        result = run_research(
            "What is kefir?",
            settings=Settings(),
            model=TestModel(call_tools=[], custom_output_args=OUTPUT_ARGS),
            clients=fake_clients(),
        )

        self.assertIsInstance(result, ResearchResult)
        self.assertGreater(result._token_usage["total_tokens"], 0)
        self.assertNotIn("_token_usage", result.model_dump())
        self.assertNotIn("_token_usage", ResearchResult.model_json_schema()["properties"])
        self.assertEqual(result.summary, OUTPUT_ARGS["summary"])
        self.assertEqual(result.claims[0].text, OUTPUT_ARGS["claims"][0]["text"])
        citation = result.claims[0].citations[0]
        self.assertEqual(citation.title, "A candidate kefir study")
        self.assertEqual(citation.doi, "10.1000/kefir")
        self.assertIsNone(citation.pmid)

    def test_unreported_provider_usage_is_not_a_free_call(self) -> None:
        from pydantic_ai.usage import RunUsage
        from investigacion.research import ResearchResult, run_research

        with patch("investigacion.research.build_research_agent") as build:
            run = build.return_value.run_sync.return_value
            run.output = ResearchResult(summary="Respuesta sin metadatos")
            run.usage = RunUsage()
            result = run_research("Example?", settings=Settings(), clients=fake_clients())
        self.assertIsNone(result._token_usage)

    def test_all_search_tools_are_callable_and_return_structured_results(self) -> None:
        from investigacion.research import build_research_agent

        clients = fake_clients()

        def respond(messages, info):
            if not any(isinstance(message, ModelResponse) for message in messages):
                return ModelResponse(
                    parts=[
                        ToolCallPart(
                            name,
                            {"query": "kefir", "limit": 1},
                            tool_call_id=f"call-{name}",
                        )
                        for name in (
                            "search_openalex",
                            "search_crossref",
                            "search_europe_pmc",
                            "search_pubmed",
                        )
                    ]
                )
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        info.output_tools[0].name,
                        OUTPUT_ARGS,
                        tool_call_id="structured-output",
                    )
                ]
            )

        agent = build_research_agent(
            settings=Settings(),
            model=FunctionModel(respond),
        )
        run = agent.run_sync("What is kefir?", deps=clients)

        for client in (
            clients.openalex,
            clients.crossref,
            clients.europe_pmc,
            clients.pubmed,
        ):
            self.assertEqual(client.calls, [("kefir", 1)])
        self.assertEqual(run.output.summary, OUTPUT_ARGS["summary"])
        tool_returns = [
            part
            for message in run.all_messages()
            for part in message.parts
            if isinstance(part, ToolReturnPart) and part.tool_name.startswith("search_")
        ]
        self.assertEqual(len(tool_returns), 4)
        for part in tool_returns:
            self.assertIsInstance(part.content, list)
            self.assertEqual(len(part.content), 1)
            self.assertIsInstance(part.content[0], AcademicResult)
            self.assertIn("kefir study", part.content[0].title)
            self.assertEqual(part.content[0].retrieval_date, date(2026, 1, 1))

    def test_failed_search_returns_empty_results_and_agent_run_completes(self) -> None:
        from investigacion.research import build_research_agent

        clients = fake_clients()

        def respond(messages, info):
            if not any(isinstance(message, ModelResponse) for message in messages):
                return ModelResponse(
                    parts=[
                        ToolCallPart(
                            "search_pubmed",
                            {"query": "kefir", "limit": 1},
                            tool_call_id="call-search-pubmed",
                        )
                    ]
                )
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        info.output_tools[0].name,
                        OUTPUT_ARGS,
                        tool_call_id="structured-output",
                    )
                ]
            )

        agent = build_research_agent(
            settings=Settings(),
            model=FunctionModel(respond),
        )
        with patch.object(
            clients.pubmed,
            "search",
            side_effect=AcademicSearchError(
                "PubMed request failed: ConnectError", source="PubMed"
            ),
        ) as search:
            with self.assertLogs("investigacion.research", level="WARNING") as logs:
                run = agent.run_sync("What is kefir?", deps=clients)

        search.assert_called_once_with("kefir", 1)
        self.assertIn("PubMed", "\n".join(logs.output))
        self.assertEqual(run.output.summary, OUTPUT_ARGS["summary"])
        tool_returns = [
            part
            for message in run.all_messages()
            for part in message.parts
            if isinstance(part, ToolReturnPart) and part.tool_name == "search_pubmed"
        ]
        self.assertEqual(len(tool_returns), 1)
        self.assertEqual(tool_returns[0].content, [])

    def test_unexpected_search_errors_return_empty_results_for_every_tool(self) -> None:
        from investigacion.research import build_research_agent

        clients = fake_clients()
        tool_names = (
            "search_openalex",
            "search_crossref",
            "search_europe_pmc",
            "search_pubmed",
        )

        def respond(messages, info):
            if not any(isinstance(message, ModelResponse) for message in messages):
                return ModelResponse(
                    parts=[
                        ToolCallPart(
                            name,
                            {"query": "kefir", "limit": 1},
                            tool_call_id=f"call-{name}",
                        )
                        for name in tool_names
                    ]
                )
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        info.output_tools[0].name,
                        OUTPUT_ARGS,
                        tool_call_id="structured-output",
                    )
                ]
            )

        agent = build_research_agent(
            settings=Settings(),
            model=FunctionModel(respond),
        )
        with (
            patch.object(clients.openalex, "search", side_effect=ConnectionError),
            patch.object(clients.crossref, "search", side_effect=ConnectionError),
            patch.object(clients.europe_pmc, "search", side_effect=ConnectionError),
            patch.object(clients.pubmed, "search", side_effect=ConnectionError),
            self.assertLogs("investigacion.research", level="WARNING") as logs,
        ):
            run = agent.run_sync("What is kefir?", deps=clients)

        self.assertEqual(run.output.summary, OUTPUT_ARGS["summary"])
        self.assertEqual(len(logs.output), 4)
        tool_returns = [
            part
            for message in run.all_messages()
            for part in message.parts
            if isinstance(part, ToolReturnPart) and part.tool_name.startswith("search_")
        ]
        self.assertEqual(len(tool_returns), 4)
        for part in tool_returns:
            self.assertEqual(part.content, [])

    def test_nan_model_id_and_base_url_come_from_config(self) -> None:
        from investigacion.research import build_nan_model

        model = build_nan_model(
            Settings(
                nan_api_key="test-secret",
                nan_base_url="https://nan.example/v1",
                nan_model="configured-chat-model",
            )
        )

        self.assertEqual(model.model_name, "configured-chat-model")
        self.assertEqual(model.provider.base_url.rstrip("/"), "https://nan.example/v1")

    def test_real_model_requires_a_key_without_exposing_configuration(self) -> None:
        from investigacion.research import build_nan_model

        with self.assertRaisesRegex(ValueError, "NAN_API_KEY"):
            build_nan_model(Settings())

    def test_candidate_citation_requires_an_authoritative_identifier(self) -> None:
        from investigacion.research import CandidateCitation

        with self.assertRaises(ValueError):
            CandidateCitation(title="Unsupported candidate")


if __name__ == "__main__":
    unittest.main()
