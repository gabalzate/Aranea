"""Behavior tests for the superuser-only DatosCol screening desk."""

import csv
import hashlib
import io
import json
import zipfile
from datetime import date

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse

from cuentas.models import Empresa
from productos.models import Producto, Version

from .models import ParCribado, SolicitudCribado
from .services import exportar_paquete

Usuario = get_user_model()


def _checksum(body):
    serialized = json.dumps(
        body, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


class CribadoViewsTestCase(TestCase):
    def setUp(self):
        self.empresa_a = Empresa.objects.create(nombre="Empresa Alfa")
        self.empresa_b = Empresa.objects.create(nombre="Empresa Beta")
        self.user_a = Usuario.objects.create_user(
            username="alfa-mesa",
            password="secreto-1",
            empresa=self.empresa_a,
        )
        self.user_b = Usuario.objects.create_user(
            username="beta-mesa",
            password="secreto-2",
            empresa=self.empresa_b,
        )
        self.superuser = Usuario.objects.create_superuser(
            username="datoscol-mesa",
            password="secreto-3",
            empresa=self.empresa_a,
        )
        self.producto_a = Producto.objects.create(
            nombre="Producto A",
            categoria="alimento",
            objetivo="venta",
            empresa=self.empresa_a,
        )
        self.version_a = Version.objects.create(
            numero=1,
            fecha=date.today(),
            producto=self.producto_a,
            empresa=self.empresa_a,
            estado=Version.Estado.CONGELADA,
        )
        self.solicitud = SolicitudCribado.objects.create(
            empresa=self.empresa_a,
            version=self.version_a,
            candidato="Contenido de polifenoles",
            package_id="pkg-mesa-a",
            parametros={
                "funciones_puntuacion": ["vina", "vinardo"],
                "semillas": [17],
                "exhaustividad": 8,
            },
            ligandos=[{"nombre": "etanol", "smiles": "CCO"}],
            dianas=[{"pdb_id": "1ABC"}],
        )
        self.mesa_url = reverse("cribado_mesa")
        self.export_url = reverse("cribado_exportar", args=[self.solicitud.pk])
        self.import_url = reverse("cribado_importar", args=[self.solicitud.pk])

    def payload(self, *, package_id=None, version_id=None, rows=None):
        source = rows or [
            {
                "compuesto": "CCO",
                "diana": "1ABC",
                "puntuacion": -7.25,
                "funcion_puntuacion": "vina",
                "semilla": 17,
                "exhaustividad": 8,
                "veredicto_redocking": "acierta_primera",
            },
            {
                "compuesto": "CCO",
                "diana": "1ABC",
                "puntuacion": -7.10,
                "funcion_puntuacion": "vinardo",
                "semilla": 17,
                "exhaustividad": 8,
                "veredicto_redocking": "",
            },
        ]
        normalized = [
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
            for row in source
        ]
        body = {
            "package_id": package_id or self.solicitud.package_id,
            "version_id": version_id or self.solicitud.version_id,
            "resultados": normalized,
        }
        return {**body, "checksum": _checksum(body)}

    def upload_json(self, payload):
        return SimpleUploadedFile(
            "resultados.json",
            json.dumps(payload).encode("utf-8"),
            content_type="application/json",
        )

    def upload_csv(self, payload):
        fields = [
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
        stream = io.StringIO(newline="")
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in payload["resultados"]:
            writer.writerow(
                {
                    "package_id": payload["package_id"],
                    "version_id": payload["version_id"],
                    **row,
                    "checksum": payload["checksum"],
                }
            )
        return SimpleUploadedFile(
            "resultados.csv",
            stream.getvalue().encode("utf-8"),
            content_type="text/csv",
        )


class MesaAccessTests(CribadoViewsTestCase):
    def test_mesa_is_superuser_only(self):
        self.client.force_login(self.user_a)

        self.assertEqual(self.client.get(self.mesa_url).status_code, 403)
        self.assertEqual(
            self.client.post(self.export_url).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                self.import_url, {"archivo": self.upload_json(self.payload())}
            ).status_code,
            403,
        )
        self.solicitud.refresh_from_db()
        self.assertEqual(
            self.solicitud.estado, SolicitudCribado.Estado.SOLICITADA
        )
        self.assertFalse(ParCribado.objects.exists())

    def test_anonymous_user_is_redirected_to_login(self):
        response = self.client.get(self.mesa_url)
        self.assertRedirects(response, f"{reverse('login')}?next={self.mesa_url}")

    def test_superuser_nav_includes_mesa_link(self):
        self.client.force_login(self.superuser)

        home = self.client.get(reverse("home"))

        self.assertContains(home, reverse("cribado_mesa"))
        self.assertContains(home, "Mesa de cribado")

        other = Client()
        other.force_login(self.user_a)
        owner_home = other.get(reverse("home"), follow=True)
        self.assertNotContains(owner_home, "Mesa de cribado")

    def test_superuser_can_open_mesa_and_see_requests(self):
        self.client.force_login(self.superuser)

        response = self.client.get(self.mesa_url)

        self.assertEqual(response.status_code, 200)
        for text in (
            "Mesa de cribado",
            "Contenido de polifenoles",
            "pkg-mesa-a",
            "Versión 1",
            "Solicitada",
            "Empresa Alfa",
        ):
            with self.subTest(text=text):
                self.assertContains(response, text)
        self.assertContains(response, self.export_url)
        self.assertContains(response, self.import_url)


class MesaExportTests(CribadoViewsTestCase):
    def test_export_action_returns_zip_and_marks_request_exported(self):
        self.client.force_login(self.superuser)

        response = self.client.post(self.export_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/zip")
        self.assertIn("attachment", response["Content-Disposition"])
        self.assertIn("pkg-mesa-a.zip", response["Content-Disposition"])
        with zipfile.ZipFile(io.BytesIO(response.content)) as bundle:
            self.assertEqual(
                set(bundle.namelist()),
                {"manifest.json", "ligands.json", "targets.json"},
            )
            manifest = json.loads(bundle.read("manifest.json"))
        self.assertEqual(manifest["package_id"], "pkg-mesa-a")
        self.solicitud.refresh_from_db()
        self.assertEqual(
            self.solicitud.estado, SolicitudCribado.Estado.EXPORTADA
        )

    def test_export_action_reports_an_invalid_state_without_downloading(self):
        exportar_paquete(self.solicitud)
        self.solicitud.transition_to(
            SolicitudCribado.Estado.EN_EJECUCION_EXTERNA
        )
        self.solicitud.transition_to(SolicitudCribado.Estado.IMPORTADA)
        self.client.force_login(self.superuser)

        response = self.client.post(self.export_url, follow=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Solo puede exportarse una solicitud")
        self.assertEqual(response["Content-Type"], "text/html; charset=utf-8")


class MesaImportTests(CribadoViewsTestCase):
    def setUp(self):
        super().setUp()
        exportar_paquete(self.solicitud)
        self.client.force_login(self.superuser)

    def test_json_import_creates_pairs_and_is_idempotent_on_reimport(self):
        first = self.client.post(
            self.import_url,
            {"archivo": self.upload_json(self.payload())},
            follow=True,
        )

        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.redirect_chain[-1][0], self.mesa_url)
        self.assertContains(first, "Resultados importados: 2 pares nuevos.")
        self.assertContains(first, "CCO")
        self.assertContains(first, "1ABC")
        self.assertEqual(self.solicitud.pares.count(), 2)
        pair = self.solicitud.pares.get(funcion_puntuacion="vina")
        self.assertEqual(pair.empresa, self.empresa_a)
        self.assertEqual(pair.estado, ParCribado.Estado.IMPORTADO)
        self.solicitud.refresh_from_db()
        self.assertEqual(
            self.solicitud.estado, SolicitudCribado.Estado.IMPORTADA
        )

        second = self.client.post(
            self.import_url,
            {"archivo": self.upload_json(self.payload())},
            follow=True,
        )

        self.assertEqual(second.redirect_chain[-1][0], self.mesa_url)
        self.assertContains(second, "Resultados importados: 0 pares nuevos.")
        self.assertEqual(self.solicitud.pares.count(), 2)
        self.solicitud.refresh_from_db()
        self.assertEqual(
            self.solicitud.estado, SolicitudCribado.Estado.IMPORTADA
        )

    def test_csv_import_creates_pairs(self):
        payload = self.payload(rows=[self.payload()["resultados"][0]])

        response = self.client.post(
            self.import_url,
            {"archivo": self.upload_csv(payload)},
            follow=True,
        )

        self.assertEqual(response.redirect_chain[-1][0], self.mesa_url)
        self.assertContains(response, "Resultados importados: 1 par nuevo.")
        self.assertEqual(self.solicitud.pares.count(), 1)
        self.assertEqual(
            self.solicitud.pares.get().compuesto,
            "CCO",
        )

    def test_import_rejects_bad_checksum_without_changes(self):
        payload = self.payload()
        payload["checksum"] = "0" * 64

        response = self.client.post(
            self.import_url,
            {"archivo": self.upload_json(payload)},
            follow=True,
        )

        self.assertEqual(response.redirect_chain[-1][0], self.mesa_url)
        self.assertContains(response, "checksum")
        self.assertFalse(ParCribado.objects.exists())
        self.solicitud.refresh_from_db()
        self.assertEqual(
            self.solicitud.estado, SolicitudCribado.Estado.EXPORTADA
        )
        self.assertEqual(self.solicitud.checksum_resultados, "")

    def test_import_rejects_mismatched_package_without_changes(self):
        payload = self.payload(package_id="paquete-de-otra-solicitud")

        response = self.client.post(
            self.import_url,
            {"archivo": self.upload_json(payload)},
            follow=True,
        )

        self.assertEqual(response.redirect_chain[-1][0], self.mesa_url)
        self.assertContains(response, "package_id")
        self.assertFalse(ParCribado.objects.exists())
        self.solicitud.refresh_from_db()
        self.assertEqual(
            self.solicitud.estado, SolicitudCribado.Estado.EXPORTADA
        )
        self.assertEqual(self.solicitud.checksum_resultados, "")

    def test_import_without_file_shows_an_error_without_changes(self):
        response = self.client.post(self.import_url, {}, follow=True)

        self.assertEqual(response.redirect_chain[-1][0], self.mesa_url)
        self.assertContains(response, "Selecciona un archivo")
        self.assertFalse(ParCribado.objects.exists())
        self.solicitud.refresh_from_db()
        self.assertEqual(
            self.solicitud.estado, SolicitudCribado.Estado.EXPORTADA
        )
