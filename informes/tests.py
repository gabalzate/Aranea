"""Model tests for tenant isolation, ontology rules and state machines."""

from datetime import date

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.db import IntegrityError, transaction
from django.test import TestCase

from cuentas.models import Empresa
from informes import models as informes_models
from productos.models import Operacion, Producto, Version

Usuario = get_user_model()


class InformesFixtureTestCase(TestCase):
    """Two companies, their users, and matching product version chains."""

    def setUp(self):
        self.empresa_a = Empresa.objects.create(nombre="Empresa Alfa")
        self.empresa_b = Empresa.objects.create(nombre="Empresa Beta")
        self.user_a = Usuario.objects.create_user(
            username="alfa", password="secreto-1", empresa=self.empresa_a
        )
        self.user_b = Usuario.objects.create_user(
            username="beta", password="secreto-2", empresa=self.empresa_b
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
        )
        self.version_b = Version.objects.create(
            numero=1,
            fecha=date.today(),
            producto=self.producto_b,
            empresa=self.empresa_b,
        )
        self.operacion_a = Operacion.objects.create(
            tipo="Mezclado",
            orden=1,
            version=self.version_a,
            empresa=self.empresa_a,
        )
        self.operacion_b = Operacion.objects.create(
            tipo="Mezclado",
            orden=1,
            version=self.version_b,
            empresa=self.empresa_b,
        )

    def execution_kwargs(self, **overrides):
        values = {
            "empresa": self.empresa_a,
            "version": self.version_a,
        }
        values.update(overrides)
        return values

    def create_execution(self, **overrides):
        return informes_models.EjecucionAnalisis.objects.create(
            **self.execution_kwargs(**overrides)
        )

    def assertion_kwargs(self, ejecucion, **overrides):
        values = {
            "empresa": self.empresa_a,
            "ejecucion": ejecucion,
            "texto": "El cacao aporta polifenoles.",
            "procedencia": "declarada",
            "certeza": "confirmada",
        }
        values.update(overrides)
        return values

    def create_assertion(self, ejecucion, **overrides):
        return informes_models.Aseveracion.objects.create(
            **self.assertion_kwargs(ejecucion, **overrides)
        )

    def revision_kwargs(self, ejecucion, **overrides):
        values = {"empresa": self.empresa_a, "ejecucion": ejecucion}
        values.update(overrides)
        return values

    def owned_records(self):
        ejecucion = self.create_execution()
        aseveracion = self.create_assertion(ejecucion)
        revision = informes_models.RevisionInforme.objects.create(
            **self.revision_kwargs(ejecucion)
        )
        return [
            (informes_models.EjecucionAnalisis, ejecucion, "detalle_fallo"),
            (informes_models.Aseveracion, aseveracion, "texto"),
            (informes_models.RevisionInforme, revision, "motivo"),
        ]


class TenantIsolationTests(InformesFixtureTestCase):
    """Company B cannot reach company A's records through for_user()."""

    def test_user_b_cannot_read_company_a_records(self):
        for model, record, _ in self.owned_records():
            with self.subTest(model=model.__name__):
                self.assertNotIn(record, model.objects.for_user(self.user_b))
                with self.assertRaises(model.DoesNotExist):
                    model.objects.for_user(self.user_b).get(pk=record.pk)

    def test_user_b_cannot_create_company_a_records(self):
        ejecucion = self.create_execution()
        cases = [
            (
                informes_models.EjecucionAnalisis,
                self.execution_kwargs(),
            ),
            (
                informes_models.Aseveracion,
                self.assertion_kwargs(ejecucion),
            ),
            (
                informes_models.RevisionInforme,
                self.revision_kwargs(ejecucion),
            ),
        ]
        for model, values in cases:
            with self.subTest(model=model.__name__):
                before = model.objects.count()
                with self.assertRaisesRegex(ValueError, "empresa"):
                    model.objects.for_user(self.user_b).create(**values)
                self.assertEqual(model.objects.count(), before)

    def test_user_b_cannot_update_company_a_records(self):
        for model, record, field in self.owned_records():
            with self.subTest(model=model.__name__):
                updated = model.objects.for_user(self.user_b).filter(
                    pk=record.pk
                ).update(**{field: "Hacked"})
                self.assertEqual(updated, 0)
                record.refresh_from_db()
                self.assertNotEqual(getattr(record, field), "Hacked")

    def test_user_b_cannot_delete_company_a_records(self):
        for model, record, _ in self.owned_records():
            with self.subTest(model=model.__name__):
                deleted, _ = model.objects.for_user(self.user_b).filter(
                    pk=record.pk
                ).delete()
                self.assertEqual(deleted, 0)
                self.assertTrue(model.objects.filter(pk=record.pk).exists())


class EmpresaMismatchTests(InformesFixtureTestCase):
    """Every parent foreign key must belong to the child's empresa."""

    def assert_rejected(self, record, parent_name):
        model = record.__class__
        before = model.objects.count()
        with self.assertRaises(ValueError) as context:
            record.save()
        self.assertIn(parent_name, str(context.exception))
        self.assertIn("empresa", str(context.exception))
        self.assertIsNone(record.pk)
        self.assertEqual(model.objects.count(), before)

    def test_execution_rejects_version_from_another_empresa(self):
        self.assert_rejected(
            informes_models.EjecucionAnalisis(
                **self.execution_kwargs(version=self.version_b)
            ),
            "version",
        )

    def test_assertion_rejects_execution_from_another_empresa(self):
        ejecucion_b = self.create_execution(
            empresa=self.empresa_b, version=self.version_b
        )
        self.assert_rejected(
            informes_models.Aseveracion(
                **self.assertion_kwargs(ejecucion_b)
            ),
            "ejecucion",
        )

    def test_assertion_rejects_operation_from_another_empresa(self):
        ejecucion = self.create_execution()
        self.assert_rejected(
            informes_models.Aseveracion(
                **self.assertion_kwargs(
                    ejecucion, operacion=self.operacion_b
                )
            ),
            "operacion",
        )

    def test_revision_rejects_execution_from_another_empresa(self):
        ejecucion_b = self.create_execution(
            empresa=self.empresa_b, version=self.version_b
        )
        self.assert_rejected(
            informes_models.RevisionInforme(
                **self.revision_kwargs(ejecucion_b)
            ),
            "ejecucion",
        )


class StateTransitionTests(InformesFixtureTestCase):
    """Only the transitions in the two state machines are accepted."""

    def test_execution_accepts_both_valid_paths(self):
        model = informes_models.EjecucionAnalisis
        for terminal in (model.Estado.FALLIDA, model.Estado.COMPLETADA):
            with self.subTest(terminal=terminal):
                ejecucion = self.create_execution()
                ejecucion.transition_to(model.Estado.EJECUTANDO)
                self.assertEqual(ejecucion.estado, model.Estado.EJECUTANDO)
                ejecucion.transition_to(terminal)
                ejecucion.refresh_from_db()
                self.assertEqual(ejecucion.estado, terminal)

    def test_execution_accepts_retry_from_fallida(self):
        model = informes_models.EjecucionAnalisis
        ejecucion = self.create_execution(estado=model.Estado.FALLIDA)
        ejecucion.transition_to(model.Estado.EJECUTANDO)
        ejecucion.refresh_from_db()
        self.assertEqual(ejecucion.estado, model.Estado.EJECUTANDO)

    def test_execution_rejects_every_invalid_transition_without_saving(self):
        model = informes_models.EjecucionAnalisis
        allowed = {
            model.Estado.PENDIENTE: {model.Estado.EJECUTANDO},
            model.Estado.EJECUTANDO: {
                model.Estado.FALLIDA,
                model.Estado.COMPLETADA,
            },
            model.Estado.FALLIDA: {model.Estado.EJECUTANDO},
            model.Estado.COMPLETADA: set(),
        }
        for source, target in self.invalid_transitions(model.Estado, allowed):
            with self.subTest(source=source, target=target):
                ejecucion = self.create_execution(estado=source)
                with self.assertRaisesRegex(ValueError, "transition"):
                    ejecucion.transition_to(target)
                self.assertEqual(ejecucion.estado, source)
                ejecucion.refresh_from_db()
                self.assertEqual(ejecucion.estado, source)

    def test_revision_accepts_all_valid_paths(self):
        model = informes_models.RevisionInforme
        terminals = (
            model.Estado.DEVUELTA,
            model.Estado.PUBLICADA,
            model.Estado.SUSTITUIDA,
            model.Estado.INVALIDADA,
        )
        for terminal in terminals:
            with self.subTest(terminal=terminal):
                ejecucion = self.create_execution()
                revision = model.objects.create(**self.revision_kwargs(ejecucion))
                revision.transition_to(model.Estado.EN_REVISION)
                self.assertEqual(revision.estado, model.Estado.EN_REVISION)
                revision.transition_to(terminal)
                revision.refresh_from_db()
                self.assertEqual(revision.estado, terminal)

    def test_revision_rejects_every_invalid_transition_without_saving(self):
        model = informes_models.RevisionInforme
        allowed = {
            model.Estado.EN_COLA: {model.Estado.EN_REVISION},
            model.Estado.EN_REVISION: {
                model.Estado.DEVUELTA,
                model.Estado.PUBLICADA,
                model.Estado.SUSTITUIDA,
                model.Estado.INVALIDADA,
            },
            model.Estado.DEVUELTA: set(),
            model.Estado.PUBLICADA: set(),
            model.Estado.SUSTITUIDA: set(),
            model.Estado.INVALIDADA: set(),
        }
        for source, target in self.invalid_transitions(model.Estado, allowed):
            with self.subTest(source=source, target=target):
                ejecucion = self.create_execution()
                revision = model.objects.create(
                    **self.revision_kwargs(ejecucion, estado=source)
                )
                with self.assertRaisesRegex(ValueError, "transition"):
                    revision.transition_to(target)
                self.assertEqual(revision.estado, source)
                revision.refresh_from_db()
                self.assertEqual(revision.estado, source)

    @staticmethod
    def invalid_transitions(states, allowed):
        for source, _label in states.choices:
            for target, _label in states.choices:
                if target not in allowed[source]:
                    yield source, target


class CertaintyInheritanceTests(InformesFixtureTestCase):
    """An assertion is no more certain than its supporting assertions."""

    def test_no_supports_returns_the_assertions_own_certainty(self):
        ejecucion = self.create_execution()
        for certeza, _label in informes_models.Aseveracion.Certeza.choices:
            with self.subTest(certeza=certeza):
                aseveracion = self.create_assertion(ejecucion, certeza=certeza)
                self.assertEqual(aseveracion.certeza_efectiva(), certeza)

    def test_returns_the_least_certainty_across_supports(self):
        ejecucion = self.create_execution()
        aseveracion = self.create_assertion(ejecucion, certeza="confirmada")
        probable = self.create_assertion(ejecucion, certeza="probable")
        plausible = self.create_assertion(ejecucion, certeza="plausible")
        aseveracion.apoyos.add(probable, plausible)
        self.assertEqual(aseveracion.certeza_efectiva(), "plausible")

    def test_a_discarded_support_makes_the_effective_certainty_discarded(self):
        ejecucion = self.create_execution()
        aseveracion = self.create_assertion(ejecucion, certeza="confirmada")
        descartada = self.create_assertion(ejecucion, certeza="descartada")
        aseveracion.apoyos.add(descartada)
        self.assertEqual(aseveracion.certeza_efectiva(), "descartada")


class OntologyFieldTests(InformesFixtureTestCase):
    """Assertions carry the provenance, certainty and review-layer fields."""

    def test_provenance_and_certainty_choices(self):
        model = informes_models.Aseveracion
        self.assertEqual(
            {value for value, _label in model.Procedencia.choices},
            {"declarada", "bibliografica", "calculada", "estimada", "medida"},
        )
        self.assertEqual(
            {value for value, _label in model.Certeza.choices},
            {"confirmada", "probable", "plausible", "hipotesis", "descartada"},
        )

    def test_review_layers_and_citation_fields_have_the_required_defaults(self):
        ejecucion = self.create_execution()
        aseveracion = self.create_assertion(ejecucion)
        self.assertEqual(aseveracion.revision_bibliografica, "pendiente")
        self.assertEqual(aseveracion.revision_estructural, "no_aplica")
        self.assertEqual(aseveracion.revision_mecanistica, "no_aplica")
        self.assertEqual(aseveracion.verificacion, "")
        for field_name in (
            "revision_bibliografica",
            "revision_estructural",
            "revision_mecanistica",
        ):
            field = aseveracion._meta.get_field(field_name)
            self.assertEqual(
                {value for value, _label in field.choices},
                {"pendiente", "verificada", "observada", "no_aplica"},
            )
        for field_name in (
            "fuente_doi",
            "fuente_pmid",
            "fuente_titulo",
            "fuente_url",
            "fuente_pasaje",
            "verificacion",
        ):
            with self.subTest(field=field_name):
                self.assertTrue(aseveracion._meta.get_field(field_name).blank)


class NullEmpresaTests(InformesFixtureTestCase):
    """The database enforces the non-null tenant foreign key."""

    def test_database_rejects_null_empresa_for_every_model(self):
        ejecucion = self.create_execution()
        cases = [
            (
                informes_models.EjecucionAnalisis,
                self.execution_kwargs(empresa=None),
            ),
            (
                informes_models.Aseveracion,
                self.assertion_kwargs(ejecucion, empresa=None),
            ),
            (
                informes_models.RevisionInforme,
                self.revision_kwargs(ejecucion, empresa=None),
            ),
        ]
        for model, values in cases:
            with self.subTest(model=model.__name__):
                before = model.objects.count()
                with self.assertRaises(IntegrityError):
                    with transaction.atomic():
                        model.objects.create(**values)
                self.assertEqual(model.objects.count(), before)


class AdminAccessTests(InformesFixtureTestCase):
    """The informes admin is restricted to DatosCol superusers."""

    model_names = ("ejecucionanalisis", "aseveracion", "revisioninforme")

    def test_staff_with_model_permissions_cannot_access_changelists(self):
        staff = Usuario.objects.create_user(
            username="staff",
            password="secreto-3",
            empresa=self.empresa_a,
            is_staff=True,
        )
        permissions = Permission.objects.filter(content_type__app_label="informes")
        staff.user_permissions.add(*permissions)
        self.client.force_login(staff)
        for model_name in self.model_names:
            with self.subTest(model=model_name):
                response = self.client.get(f"/admin/informes/{model_name}/")
                self.assertEqual(response.status_code, 403)

    def test_superuser_can_access_changelists(self):
        superuser = Usuario.objects.create_superuser(
            username="datoscol", password="secreto-4", empresa=self.empresa_a
        )
        self.client.force_login(superuser)
        for model_name in self.model_names:
            with self.subTest(model=model_name):
                response = self.client.get(f"/admin/informes/{model_name}/")
                self.assertEqual(response.status_code, 200)
