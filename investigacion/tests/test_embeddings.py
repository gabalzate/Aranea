import json
import unittest
from unittest.mock import patch

import httpx
import respx

from investigacion import EmbeddingsClient
from investigacion.config import Settings


EMBEDDINGS_URL = "https://nan.example/v1/embeddings"


class EmbeddingsClientTests(unittest.TestCase):
    def settings(self) -> Settings:
        return Settings(
            nan_api_key="test-secret",
            nan_base_url="https://nan.example/v1",
            nan_embedding_model="configured-embedding-model",
        )

    @respx.mock
    def test_embeds_configured_model_and_parses_vectors(self) -> None:
        route = respx.post(EMBEDDINGS_URL).mock(
            return_value=httpx.Response(
                200,
                json={
                    "data": [
                        {"index": 0, "embedding": [0.1, 0.2]},
                        {"index": 1, "embedding": [0.3, 0.4]},
                    ]
                },
            )
        )

        vectors = EmbeddingsClient(settings=self.settings()).embed(
            ["Horneado", "Baking"]
        )

        self.assertEqual(vectors, [[0.1, 0.2], [0.3, 0.4]])
        request = route.calls.last.request
        self.assertEqual(
            json.loads(request.content),
            {
                "model": "configured-embedding-model",
                "input": ["Horneado", "Baking"],
            },
        )
        self.assertEqual(request.headers["Authorization"], "Bearer test-secret")

    @respx.mock
    def test_retries_429_with_shared_backoff_then_succeeds(self) -> None:
        route = respx.post(EMBEDDINGS_URL).mock(
            side_effect=[
                httpx.Response(429),
                httpx.Response(
                    200, json={"data": [{"index": 0, "embedding": [0.5]}]}
                ),
            ]
        )

        with patch("investigacion.http.time.sleep") as sleep:
            vectors = EmbeddingsClient(settings=self.settings()).embed(["Tostado"])

        self.assertEqual(vectors, [[0.5]])
        self.assertEqual(route.call_count, 2)
        sleep.assert_called_once_with(0.5)


if __name__ == "__main__":
    unittest.main()
