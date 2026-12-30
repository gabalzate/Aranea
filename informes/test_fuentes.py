from django.core.exceptions import ValidationError

from productos.models import Version

from .fuentes import guardar_fuentes, leer_fuentes
from .models import RevisionInforme
from .tests import InformesFixtureTestCase


class FuenteTests(InformesFixtureTestCase):
    def setUp(self):
        super().setUp()
        self.run_a = self.create_execution(estado="ejecutando")
        self.claim = self.create_assertion(
            self.run_a, operacion=self.operacion_a, verificacion="verified",
            certeza="hipotesis", fuente_doi="10.1000/legacy",
        )
        self.scope = dict(
            empresa_id=self.empresa_a.pk,
            ejecucion_id=self.run_a.pk,
            version_id=self.version_a.pk,
        )
        self.source = dict(
            identificador="doi:10.1000/a", version_fuente="v1",
            acceso="resumen", ubicacion="Resumen, oración 2",
            pasaje="Síntesis permitida.", alimento="papa", tratamiento="horno",
            resultado="cambio", limites="sin comparación", verificacion="verified",
        )

    def test_multiple_versions_and_inaccessible_metadata(self):
        data = [
            self.source,
            dict(self.source, version_fuente="v2", acceso="texto_completo",
                 ubicacion="§2.2, tabla 1"),
            dict(identificador="pmid:123", version_fuente="2025", acceso="metadatos"),
        ]
        self.assertEqual(leer_fuentes(self.claim, **self.scope), [])
        saved = guardar_fuentes(self.claim, data, **self.scope)
        rows = leer_fuentes(self.claim, **self.scope)
        self.assertEqual(rows, saved)
        self.assertEqual(len(rows), 3)
        for row, expected in zip(rows, data):
            for name, value in expected.items():
                self.assertEqual(getattr(row, name), value)
            self.assertEqual(row.respaldo, "sin_evaluar")
            self.assertEqual(row.aplicabilidad, "sin_evaluar")
        self.assertEqual(rows[-1].verificacion, "pending")
        self.assertFalse(rows[-1].pasaje)
        self.claim.refresh_from_db()
        self.assertEqual(self.claim.certeza, "hipotesis")
        self.assertEqual(self.claim.fuente_doi, "10.1000/legacy")
        self.assertEqual(self.claim.revision_bibliografica, "pendiente")

    def test_invalid_set_leaves_no_rows(self):
        for override in [
            dict(identificador=" "), dict(version_fuente=" "),
            dict(acceso="otro"), dict(acceso="metadatos"),
            dict(pasaje=" "), dict(ubicacion=" "), dict(verificacion="ok"),
            dict(respaldo="directo"), dict(aplicabilidad="aplicable"),
            dict(empresa_id=self.empresa_b.pk),
        ]:
            bad = dict(self.source, identificador="doi:10.1000/b")
            bad.update(override)
            with self.subTest(override=override):
                with self.assertRaises(ValidationError):
                    guardar_fuentes(self.claim, [self.source, bad], **self.scope)
                self.assertEqual(leer_fuentes(self.claim, **self.scope), [])
        with self.assertRaises(ValidationError):
            guardar_fuentes(self.claim, [], **self.scope)

    def test_identity_is_unique_per_claim_and_set_is_immutable(self):
        with self.assertRaises(ValidationError):
            guardar_fuentes(self.claim, [
                self.source, dict(self.source, identificador=" DOI:10.1000/A "),
            ], **self.scope)
        rows = guardar_fuentes(self.claim, [self.source], **self.scope)
        with self.assertRaises(ValidationError):
            guardar_fuentes(self.claim, [dict(self.source, version_fuente="v2")], **self.scope)
        self.assertEqual(leer_fuentes(self.claim, **self.scope), rows)
        other = self.create_assertion(self.run_a)
        self.assertEqual(len(guardar_fuentes(other, [self.source], **self.scope)), 1)
        rows[0].respaldo = "directo"
        with self.assertRaises(ValidationError):
            rows[0].save()
        self.assertEqual(leer_fuentes(self.claim, **self.scope)[0].respaldo, "sin_evaluar")

    def assert_denied(self, **overrides):
        scope = {**self.scope, **overrides}
        with self.assertRaises(ValidationError):
            leer_fuentes(self.claim, **scope)
        with self.assertRaises(ValidationError):
            guardar_fuentes(self.claim, [self.source], **scope)

    def test_expected_context_and_forged_claim(self):
        self.assert_denied(empresa_id=self.empresa_b.pk)
        self.assert_denied(ejecucion_id=self.create_execution().pk)
        self.assert_denied(version_id=self.version_b.pk)
        self.claim.operacion = self.operacion_b
        self.assert_denied()

    def test_stale_links_are_checked_in_storage(self):
        for record in [
            self.producto_a, self.version_a, self.operacion_a, self.run_a, self.claim,
        ]:
            with self.subTest(record=record):
                query = type(record).objects.filter(pk=record.pk)
                query.update(empresa=self.empresa_b)
                try:
                    self.assert_denied()
                finally:
                    query.update(empresa=self.empresa_a)
        other = Version.objects.create(
            empresa=self.empresa_a, producto=self.producto_a,
            numero=2, fecha=self.version_a.fecha,
        )
        self.operacion_a.version = other
        self.operacion_a.save()
        self.assert_denied()

    def test_completed_or_reviewed_runs_are_read_only(self):
        rows = guardar_fuentes(self.claim, [self.source], **self.scope)
        other = self.create_assertion(self.run_a)
        self.run_a.transition_to("completada")
        with self.assertRaises(ValidationError):
            guardar_fuentes(other, [self.source], **self.scope)
        self.assertEqual(leer_fuentes(self.claim, **self.scope), rows)
        self.run_a.estado = "ejecutando"
        self.run_a.save()
        RevisionInforme.objects.create(**self.revision_kwargs(self.run_a, estado="publicada"))
        with self.assertRaises(ValidationError):
            guardar_fuentes(other, [self.source], **self.scope)
        self.assertEqual(leer_fuentes(other, **self.scope), [])
