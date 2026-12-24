"""Behavior tests for screening packages, imports, commands and tenants."""

import csv
import hashlib
import io
import json
import tempfile
import zipfile
from datetime import date
from decimal import Decimal
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from cuentas.managers import TenantManager
from cuentas.models import Empresa
from productos.models import Producto, Version

from .models import ParCribado, SolicitudCribado
from .services import exportar_paquete, importar_resultados

Usuario = get_user_model()


def _checksum(body):
    serialized = json.dumps(
        body, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


class CribadoFixtureTestCase(TestCase):
    def setUp(self):
        self.empresa_a = Empresa.objects.create(nombre="Empresa Alfa")
        self.empresa_b = Empresa.objects.create(nombre="Empresa Beta")
        self.user_a = Usuario.objects.create_user(
            username="alfa-cribado", password="secreto-1", empresa=self.empresa_a
        )
        self.user_b = Usuario.objects.create_user(
            username="beta-cribado", password="secreto-2", empresa=self.empresa_b
        )
        self.producto_a = Producto.objects.create(
            nombre="Producto A",
            categoria="alimento",
            objetivo="venta",
            empresa=self.empresa_a,
        )
        self.producto_b = Producto.objects.create(
            nombre="Producto B",
            categoria="alimento",
            objetivo="venta",
            empresa=self.empresa_b,
        )
        self.version_a = Version.objects.create(
            numero=1,
            fecha=date.today(),
            producto=self.producto_a,
            empresa=self.empresa_a,
            estado=Version.Estado.CONGELADA,
        )
        self.version_b = Version.objects.create(
            numero=1,
            fecha=date.today(),
            producto=self.producto_b,
            empresa=self.empresa_b,
            estado=Version.Estado.CONGELADA,
        )
        self.solicitud = SolicitudCribado.objects.create(
            empresa=self.empresa_a,
            version=self.version_a,
            candidato="Contenido de polifenoles",
            package_id="pkg-cribado-a",
            parametros={
                "funciones_puntuacion": ["vina", "vinardo"],
                "semillas": [17, 23],
                "exhaustividad": 16,
            },
            ligandos=[
                {"nombre": "catequina", "smiles": "C1=CC=C(C=C1)O"},
                {"nombre": "etanol", "smiles": "CCO", "estructura_3d": "3D"},
            ],
            dianas=[
                {
                    "pdb_id": "1ABC",
                    "caja": {"centro": [1, 2, 3], "tamano": [20, 20, 20]},
                }
            ],
        )

    def payload(self, *, package_id=None, version_id=None, resultados=None):
        rows = resultados or [
            {
                "compuesto": "CCO",
                "diana": "1ABC",
                "puntuacion": "-7.25",
                "funcion_puntuacion": "vina",
                "semilla": 17,
                "exhaustividad": 16,
                "veredicto_redocking": "acierta_primera",
            },
            {
                "compuesto": "CCO",
                "diana": "1ABC",
                "puntuacion": "-7.10",
                "funcion_puntuacion": "vinardo",
                "semilla": 23,
                "exhaustividad": 16,
                "veredicto_redocking": "",
            },
        ]
        normalized = []
        for row in rows:
            normalized.append(
                {
                    "compuesto": row["compuesto"],
                    "diana": row["diana"],
                    "puntuacion": str(row["puntuacion"]),
                    "funcion_puntuacion": row.get("funcion_puntuacion", "vina"),
                    "semilla": row.get("semilla"),
                    "exhaustividad": row.get("exhaustividad"),
                    "veredicto_redocking": row.get("veredicto_redocking", ""),
                    "estado": row.get("estado", "importado"),
                }
            )
        body = {
            "package_id": package_id or self.solicitud.package_id,
            "version_id": version_id or self.solicitud.version_id,
            "resultados": normalized,
        }
        return {**body, "checksum": _checksum(body)}


class ExportTests(CribadoFixtureTestCase):
    def test_export_builds_zip_manifest_and_marks_exportada(self):
        archive = exportar_paquete(self.solicitud)

        self.assertIsInstance(archive, bytes)
        with zipfile.ZipFile(io.BytesIO(archive)) as bundle:
            self.assertEqual(
                set(bundle.namelist()),
                {"manifest.json", "ligands.json", "targets.json"},
            )
            manifest = json.loads(bundle.read("manifest.json"))
            ligands = json.loads(bundle.read("ligands.json"))
            targets = json.loads(bundle.read("targets.json"))
        self.assertEqual(manifest["package_id"], "pkg-cribado-a")
        self.assertEqual(manifest["solicitud_id"], self.solicitud.pk)
        self.assertEqual(manifest["version_id"], self.version_a.pk)
        self.assertIsNone(manifest["ontology_version_id"])
        self.assertEqual(manifest["parametros"], self.solicitud.parametros)
        self.assertEqual(ligands, self.solicitud.ligandos)
        self.assertEqual(targets, self.solicitud.dianas)
        self.solicitud.refresh_from_db()
        self.assertEqual(
            self.solicitud.estado, SolicitudCribado.Estado.EXPORTADA
        )


class ImportTests(CribadoFixtureTestCase):
    def setUp(self):
        super().setUp()
        exportar_paquete(self.solicitud)

    def test_import_creates_pairs_and_marks_importada(self):
        created = importar_resultados(self.solicitud, self.payload())

        self.assertEqual(created, 2)
        self.assertEqual(self.solicitud.pares.count(), 2)
        pair = self.solicitud.pares.get(funcion_puntuacion="vina")
        self.assertEqual(pair.empresa, self.empresa_a)
        self.assertEqual(pair.compuesto, "CCO")
        self.assertEqual(pair.diana, "1ABC")
        self.assertEqual(pair.puntuacion, Decimal("-7.2500"))
        self.assertEqual(pair.semilla, 17)
        self.assertEqual(pair.exhaustividad, 16)
        self.assertEqual(pair.veredicto_redocking, "acierta_primera")
        self.assertEqual(pair.estado, ParCribado.Estado.IMPORTADO)
        self.solicitud.refresh_from_db()
        self.assertEqual(
            self.solicitud.estado, SolicitudCribado.Estado.IMPORTADA
        )

    def test_reimporting_same_checksum_is_idempotent(self):
        payload = self.payload()
        self.assertEqual(importar_resultados(self.solicitud, payload), 2)

        self.assertEqual(importar_resultados(self.solicitud, payload), 0)

        self.assertEqual(self.solicitud.pares.count(), 2)
        self.solicitud.refresh_from_db()
        self.assertEqual(
            self.solicitud.estado, SolicitudCribado.Estado.IMPORTADA
        )

    def test_mismatched_package_id_is_rejected_without_changes(self):
        payload = self.payload(package_id="paquete-de-otra-solicitud")

        with self.assertRaisesRegex(ValueError, "package_id"):
            importar_resultados(self.solicitud, payload)

        self.assertEqual(self.solicitud.pares.count(), 0)
        self.solicitud.refresh_from_db()
        self.assertEqual(self.solicitud.estado, SolicitudCribado.Estado.EXPORTADA)
        self.assertEqual(self.solicitud.checksum_resultados, "")

    def test_mismatched_version_id_is_rejected_without_changes(self):
        payload = self.payload(version_id=self.version_a.pk + 100)

        with self.assertRaisesRegex(ValueError, "version_id"):
            importar_resultados(self.solicitud, payload)

        self.assertEqual(self.solicitud.pares.count(), 0)
        self.solicitud.refresh_from_db()
        self.assertEqual(self.solicitud.estado, SolicitudCribado.Estado.EXPORTADA)

    def test_bad_checksum_is_rejected_without_changes(self):
        payload = self.payload()
        payload["checksum"] = "0" * 64

        with self.assertRaisesRegex(ValueError, "checksum"):
            importar_resultados(self.solicitud, payload)

        self.assertEqual(self.solicitud.pares.count(), 0)
        self.solicitud.refresh_from_db()
        self.assertEqual(self.solicitud.estado, SolicitudCribado.Estado.EXPORTADA)

    def test_invalid_result_schema_is_rejected_without_changes(self):
        payload = self.payload()
        del payload["resultados"][0]["puntuacion"]

        with self.assertRaisesRegex(ValueError, "puntuacion"):
            importar_resultados(self.solicitud, payload)

        self.assertEqual(self.solicitud.pares.count(), 0)
        self.solicitud.refresh_from_db()
        self.assertEqual(self.solicitud.estado, SolicitudCribado.Estado.EXPORTADA)


class SolicitudModelTests(CribadoFixtureTestCase):
    def test_non_frozen_version_is_rejected(self):
        self.version_a.estado = Version.Estado.BORRADOR
        self.version_a.save(update_fields=["estado"])
        before = SolicitudCribado.objects.count()

        with self.assertRaisesRegex(ValueError, "congelada"):
            SolicitudCribado.objects.create(
                empresa=self.empresa_a,
                version=self.version_a,
                candidato="Otro candidato",
            )

        self.assertEqual(SolicitudCribado.objects.count(), before)

    def test_state_transitions_follow_the_screening_order(self):
        with self.assertRaisesRegex(ValueError, "transición"):
            self.solicitud.transition_to(SolicitudCribado.Estado.IMPORTADA)
        exportar_paquete(self.solicitud)
        with self.assertRaisesRegex(ValueError, "transición"):
            self.solicitud.transition_to(SolicitudCribado.Estado.IMPORTADA)
        self.solicitud.transition_to(
            SolicitudCribado.Estado.EN_EJECUCION_EXTERNA
        )
        importar_resultados(self.solicitud, self.payload())
        self.solicitud.transition_to(SolicitudCribado.Estado.VERIFICADA)
        self.solicitud.refresh_from_db()
        self.assertEqual(self.solicitud.estado, SolicitudCribado.Estado.VERIFICADA)


class TenantIsolationTests(CribadoFixtureTestCase):
    def test_company_b_cannot_read_export_or_import_company_a_records(self):
        for model in (SolicitudCribado, ParCribado):
            self.assertFalse(model._meta.get_field("empresa").null)
            self.assertIsInstance(model.objects, TenantManager)

        scoped = SolicitudCribado.objects.for_user(self.user_b)
        with self.assertRaises(SolicitudCribado.DoesNotExist):
            scoped.get(pk=self.solicitud.pk)
        self.assertEqual(
            scoped.filter(pk=self.solicitud.pk).update(candidato="Intruso"), 0
        )
        self.assertEqual(scoped.filter(pk=self.solicitud.pk).delete(), (0, {}))
        with self.assertRaisesRegex(ValueError, "empresa"):
            scoped.create(
                empresa=self.empresa_a,
                version=self.version_a,
                candidato="Intruso",
            )
        with self.assertRaises(SolicitudCribado.DoesNotExist):
            exportar_paquete(scoped.get(pk=self.solicitud.pk))
        with self.assertRaises(SolicitudCribado.DoesNotExist):
            importar_resultados(scoped.get(pk=self.solicitud.pk), self.payload())

        self.solicitud.refresh_from_db()
        self.assertEqual(self.solicitud.candidato, "Contenido de polifenoles")
        self.assertEqual(self.solicitud.estado, SolicitudCribado.Estado.SOLICITADA)
        self.assertEqual(self.solicitud.pares.count(), 0)

    def test_child_rejects_a_parent_from_another_company(self):
        before = ParCribado.objects.count()

        with self.assertRaisesRegex(ValueError, "empresa"):
            ParCribado.objects.create(
                solicitud=self.solicitud,
                empresa=self.empresa_b,
                compuesto="CCO",
                diana="1ABC",
                funcion_puntuacion="vina",
            )

        self.assertEqual(ParCribado.objects.count(), before)


class ManagementCommandTests(CribadoFixtureTestCase):
    def test_export_command_writes_zip_to_the_requested_path(self):
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "paquete.zip"
            output = io.StringIO()

            call_command(
                "exportar_cribado", self.solicitud.pk, str(destination), stdout=output
            )

            self.assertTrue(destination.is_file())
            with zipfile.ZipFile(destination) as bundle:
                manifest = json.loads(bundle.read("manifest.json"))
            self.assertEqual(manifest["package_id"], self.solicitud.package_id)
            self.assertIn("Paquete exportado", output.getvalue())
        self.solicitud.refresh_from_db()
        self.assertEqual(self.solicitud.estado, SolicitudCribado.Estado.EXPORTADA)

    def test_import_command_reads_csv(self):
        exportar_paquete(self.solicitud)
        payload = self.payload(resultados=[self.payload()["resultados"][0]])
        fieldnames = [
            "package_id",
            "version_id",
            "compuesto",
            "diana",
            "puntuacion",
            "funcion_puntuacion",
            "semilla",
            "exhaustividad",
            "veredicto_redocking",
            "estado",
            "checksum",
        ]
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "resultados.csv"
            with source.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerow(
                    {
                        "package_id": payload["package_id"],
                        "version_id": payload["version_id"],
                        **payload["resultados"][0],
                        "checksum": payload["checksum"],
                    }
                )
            output = io.StringIO()

            call_command(
                "importar_cribado", self.solicitud.pk, str(source), stdout=output
            )

            self.assertIn("1 par nuevo", output.getvalue())
        self.assertEqual(self.solicitud.pares.count(), 1)
        self.solicitud.refresh_from_db()
        self.assertEqual(self.solicitud.estado, SolicitudCribado.Estado.IMPORTADA)

    def test_commands_report_missing_requests_clearly(self):
        with self.assertRaisesRegex(CommandError, "No existe"):
            call_command("exportar_cribado", 999999)
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "resultados.json"
            source.write_text("{}", encoding="utf-8")
            with self.assertRaisesRegex(CommandError, "No existe"):
                call_command("importar_cribado", 999999, str(source))
