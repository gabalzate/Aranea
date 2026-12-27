"""Repeatable end-to-end functional acceptance with controlled research."""

from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase

from cuentas.models import Empresa
from ontologia.models import VersionOntologia
from productos.models import Producto


class AcceptanceCommandTests(TestCase):
    def test_every_acceptance_case_passes_and_rolls_back_its_records(self):
        counts_before = (
            Empresa.objects.count(),
            Producto.objects.count(),
            get_user_model().objects.count(),
            VersionOntologia.objects.count(),
        )
        output = StringIO()

        call_command("aceptacion", stdout=output)

        report = output.getvalue()
        self.assertEqual(report.count("PASÓ"), 7, report)
        self.assertNotIn("FALLÓ", report)
        self.assertIn("Resultado: 7/7 casos pasaron.", report)
        self.assertIn("Datos de desarrollo: sin cambios.", report)
        self.assertEqual(
            counts_before,
            (
                Empresa.objects.count(),
                Producto.objects.count(),
                get_user_model().objects.count(),
                VersionOntologia.objects.count(),
            ),
        )
