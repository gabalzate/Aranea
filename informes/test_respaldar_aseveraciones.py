"""Tests for backfilling supporting passages on existing assertions."""

from io import StringIO
from unittest import mock

from django.core.management import call_command

from informes.tests import InformesFixtureTestCase


class BackfillAssertionsCommandTests(InformesFixtureTestCase):
    def test_fills_only_empty_passages_for_the_selected_company(self):
        ejecucion_a = self.create_execution()
        ejecucion_b = self.create_execution(
            empresa=self.empresa_b, version=self.version_b
        )
        objetivo = self.create_assertion(
            ejecucion_a,
            fuente_doi="10.1000/found",
            fuente_pmid="12345678",
            fuente_titulo="Estudio respaldado",
            fuente_url="https://doi.org/10.1000/found",
            fuente_pasaje="",
            verificacion="verified",
            revision_bibliografica="observada",
        )
        sin_fuente = self.create_assertion(
            ejecucion_a,
            fuente_doi="10.1000/missing",
            fuente_titulo="Estudio sin resumen",
            fuente_pasaje="",
            verificacion="verified",
        )
        self.create_assertion(
            ejecucion_a,
            fuente_doi="10.1000/existing",
            fuente_pasaje="Pasaje existente.",
        )
        self.create_assertion(ejecucion_a, fuente_pasaje="")
        otra_empresa = self.create_assertion(
            ejecucion_b,
            empresa=self.empresa_b,
            fuente_doi="10.1000/found",
            fuente_pasaje="",
        )
        campos_antes = type(objetivo).objects.values().get(pk=objetivo.pk)
        output = StringIO()

        def fake_resolver(doi=None, pmid=None, title=None):
            if doi == "10.1000/found":
                return "Pasaje científico recuperado."
            return ""

        with mock.patch(
            "informes.management.commands.respaldar_aseveraciones.resolver_pasaje", side_effect=fake_resolver
        ) as resolver:
            call_command(
                "respaldar_aseveraciones",
                empresa=self.empresa_a.pk,
                stdout=output,
            )

        objetivo.refresh_from_db()
        sin_fuente.refresh_from_db()
        otra_empresa.refresh_from_db()
        self.assertEqual(objetivo.fuente_pasaje, "Pasaje científico recuperado.")
        self.assertEqual(sin_fuente.fuente_pasaje, "")
        self.assertEqual(otra_empresa.fuente_pasaje, "")
        self.assertEqual(resolver.call_count, 2)
        campos_despues = type(objetivo).objects.values().get(pk=objetivo.pk)
        self.assertEqual(
            {key: value for key, value in campos_despues.items() if key != "fuente_pasaje"},
            {key: value for key, value in campos_antes.items() if key != "fuente_pasaje"},
        )
        summary = output.getvalue()
        self.assertIn("Aseveraciones respaldadas: 1", summary)
        self.assertIn("Aseveraciones aún sin pasaje: 1", summary)
