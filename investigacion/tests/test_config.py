import tempfile
import unittest
from pathlib import Path

from investigacion.config import get_settings


class ConfigTests(unittest.TestCase):
    def write_env(self, directory: str, content: str) -> Path:
        path = Path(directory) / ".env"
        path.write_text(content, encoding="utf-8")
        return path

    def test_reads_dotenv_and_uses_nan_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = self.write_env(directory, "NAN_API_KEY=file-secret\n")
            settings = get_settings(environ={}, env_file=path)

        self.assertEqual(settings.nan_api_key, "file-secret")
        self.assertEqual(settings.nan_base_url, "https://api.nan.builders/v1")
        self.assertEqual(settings.nan_model, "qwen4-max")
        self.assertEqual(settings.nan_embedding_model, "qwen3-embedding")
        self.assertIsNone(settings.openalex_mailto)
        self.assertTrue(settings.has_nan_api_key)

    def test_environment_wins_and_secret_is_not_rendered(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = self.write_env(
                directory,
                "NAN_API_KEY=file-secret\nNAN_BASE_URL=https://file.invalid/v1\nNAN_MODEL=file-model\nNAN_EMBEDDING_MODEL=file-embedding-model\n",
            )
            settings = get_settings(
                environ={
                    "NAN_API_KEY": "environment-secret",
                    "NAN_BASE_URL": "https://environment.invalid/v1",
                    "NAN_MODEL": "environment-model",
                    "NAN_EMBEDDING_MODEL": "environment-embedding-model",
                    "OPENALEX_MAILTO": "research@example.org",
                },
                env_file=path,
            )

        self.assertEqual(settings.nan_api_key, "environment-secret")
        self.assertEqual(settings.nan_base_url, "https://environment.invalid/v1")
        self.assertEqual(settings.nan_model, "environment-model")
        self.assertEqual(
            settings.nan_embedding_model, "environment-embedding-model"
        )
        self.assertEqual(settings.openalex_mailto, "research@example.org")
        self.assertNotIn("environment-secret", repr(settings))
        self.assertNotIn("environment-secret", str(settings))
        self.assertNotIn("environment-secret", f"{settings}")
        self.assertIs(settings.has_nan_api_key, True)

    def test_only_matched_surrounding_quotes_are_stripped(self) -> None:
        cases = {
            "single": "'quoted-secret'",
            "double": '"quoted-secret"',
            "unmatched_single": "'quoted-secret",
            "unmatched_double": '"quoted-secret',
            "mismatched": "'quoted-secret\"",
        }
        expected = {
            "single": "quoted-secret",
            "double": "quoted-secret",
            "unmatched_single": "'quoted-secret",
            "unmatched_double": '"quoted-secret',
            "mismatched": "'quoted-secret\"",
        }
        for name, raw_value in cases.items():
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                path = self.write_env(directory, f"NAN_API_KEY={raw_value}\n")
                settings = get_settings(environ={}, env_file=path)
                self.assertEqual(settings.nan_api_key, expected[name])

    def test_missing_key_has_a_boolean_presence_check(self) -> None:
        settings = get_settings(environ={}, env_file="/nonexistent/.env")
        self.assertIsNone(settings.nan_api_key)
        self.assertFalse(settings.has_nan_api_key)


if __name__ == "__main__":
    unittest.main()
