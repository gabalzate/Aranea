"""Behavior tests for candidate attributes, declarations and hypotheses."""

from decimal import Decimal
from io import StringIO
from unittest import mock

from django.core.management import call_command

from composicion.models import ResultadoComposicion
from cuentas.managers import TenantManager
from informes.models import Aseveracion, EjecucionAnalisis, RevisionInforme
from informes.tests import InformesFixtureTestCase
from ontologia.models import Compuesto, NormaAplicable, VersionOntologia

from .models import AtributoCandidato, Declaracion, Hipotesis
from .pipeline import generar_atributos


class AtributosFixtureTestCase(InformesFixtureTestCase):
    def setUp(self):
        super().setUp()
        self.compuesto = Compuesto.objects.create(nombre="Quercetina")

    def publicar_composicion(self):
        ejecucion = self.create_execution(
            tipo=EjecucionAnalisis.Tipo.COMPOSICION,
            estado=EjecucionAnalisis.Estado.COMPLETADA,
        )
        ResultadoComposicion.objects.create(
            empresa=self.empresa_a,
            ejecucion=ejecucion,
            version=self.version_a,
            compuesto=self.compuesto,
            cantidad_estimada=Decimal("100"),
            unidad="mg",
            procedencia=ResultadoComposicion.Procedencia.ESTIMADA,
            certeza=Aseveracion.Certeza.PROBABLE,
        )
        RevisionInforme.objects.create(
            **self.revision_kwargs(
                ejecucion, estado=RevisionInforme.Estado.PUBLICADA
            )
        )
        return ejecucion

    def crear_norma(self, **overrides):
        values = {
            "norma": "Resolución INVIMA 810",
            "articulo": "Artículo 10",
            "condicion": "Declaración de contenido de Quercetina",
            "umbral": ">= 50 mg",
        }
        values.update(overrides)
        return NormaAplicable.objects.create(**values)


class GenerarAtributosTests(AtributosFixtureTestCase):
    def test_attributes_require_a_published_composition(self):
        research = mock.Mock(return_value="¿Cuál es el mecanismo?")

        with self.assertRaisesRegex(ValueError, "composición.*publicada"):
            generar_atributos(self.version_a, research=research)

        research.assert_not_called()
        self.assertFalse(EjecucionAnalisis.objects.exists())
        self.assertFalse(AtributoCandidato.objects.exists())
        self.assertFalse(RevisionInforme.objects.exists())

    def test_matching_norm_yields_composition_candidate_and_pending_supports(self):
        self.publicar_composicion()
        self.crear_norma()

        generar_atributos(self.version_a)

        candidato = AtributoCandidato.objects.get(
            nombre="Contenido de Quercetina"
        )
        self.assertEqual(
            candidato.via_evidencia, AtributoCandidato.ViaEvidencia.COMPOSICION
        )
        self.assertIn("100 mg", candidato.soportes_presentes)
        self.assertIn("laboratorio", candidato.soportes_pendientes)
        self.assertEqual(candidato.declaraciones.count(), 1)

    def test_nonmatching_norm_threshold_creates_no_declaration(self):
        self.publicar_composicion()
        self.crear_norma(umbral="> 100 mg")

        generar_atributos(self.version_a)

        self.assertTrue(
            AtributoCandidato.objects.filter(
                nombre="Contenido de Quercetina"
            ).exists()
        )
        self.assertFalse(Declaracion.objects.exists())

    def test_declaration_links_to_its_matching_norm(self):
        self.publicar_composicion()
        norma = self.crear_norma()

        generar_atributos(self.version_a)

        declaracion = Declaracion.objects.get()
        self.assertEqual(declaracion.norma, norma)
        self.assertEqual(declaracion.categoria, "contenido")
        self.assertIn("Quercetina", declaracion.texto)
        self.assertIn(norma.norma, declaracion.via_regulatoria)
        self.assertIn("100 mg", declaracion.soportes)
        self.assertIn("regulatoria", declaracion.pendientes)

    def test_composition_candidate_is_independent_of_pending_docking(self):
        self.publicar_composicion()

        generar_atributos(self.version_a)

        composicional = AtributoCandidato.objects.get(
            nombre="Contenido de Quercetina"
        )
        cribado = AtributoCandidato.objects.get(
            nombre="Mecanismo potencial de Quercetina"
        )
        self.assertEqual(composicional.estado, "candidato")
        self.assertNotIn("cribado", composicional.soportes_pendientes.lower())
        self.assertEqual(cribado.via_evidencia, "cribado")
        self.assertIn("cribado", cribado.soportes_pendientes.lower())
        self.assertEqual(cribado.estado, "candidato")

    def test_open_mechanistic_hypothesis_uses_bounded_injected_research(self):
        self.publicar_composicion()
        enunciado = "¿Qué interacción molecular podría explicar el efecto?"
        research = mock.Mock(return_value=enunciado)

        generar_atributos(self.version_a, research=research)

        research.assert_called_once()
        question = research.call_args.args[0]
        self.assertIn("Quercetina", question)
        self.assertNotIn(self.empresa_a.nombre, question)
        self.assertNotIn(self.producto_a.nombre, question)
        hipotesis = Hipotesis.objects.get()
        self.assertEqual(hipotesis.enunciado, enunciado)
        self.assertEqual(hipotesis.estado, Hipotesis.Estado.ABIERTA)
        self.assertIn("Cribado molecular", hipotesis.evidencia_cierre)

    def test_success_creates_assertions_and_a_queued_review(self):
        self.publicar_composicion()

        revision = generar_atributos(self.version_a)

        ejecucion = revision.ejecucion
        self.assertEqual(ejecucion.tipo, EjecucionAnalisis.Tipo.ATRIBUTOS)
        self.assertEqual(ejecucion.estado, EjecucionAnalisis.Estado.COMPLETADA)
        self.assertEqual(ejecucion.atributos_candidatos.count(), 2)
        self.assertEqual(
            ejecucion.aseveraciones.count(),
            ejecucion.atributos_candidatos.count(),
        )
        for aseveracion in ejecucion.aseveraciones.all():
            self.assertEqual(
                aseveracion.procedencia, Aseveracion.Procedencia.ESTIMADA
            )
            self.assertEqual(aseveracion.certeza, Aseveracion.Certeza.PLAUSIBLE)
        self.assertEqual(revision.estado, RevisionInforme.Estado.EN_COLA)
        self.assertEqual(revision.empresa, self.empresa_a)

    def test_execution_records_active_ontology_version(self):
        self.publicar_composicion()
        ontology_version = VersionOntologia.objects.create(
            numero=5,
            estado=VersionOntologia.Estado.ACTIVA,
            cambios="Attributes ontology.",
        )

        revision = generar_atributos(self.version_a)

        self.assertEqual(revision.ejecucion.version_ontologia, ontology_version)

    def test_failure_marks_execution_failed_with_cause_and_no_partial_records(self):
        self.publicar_composicion()

        def failing_research(_question):
            raise RuntimeError("servicio de investigación no disponible")

        with self.assertRaisesRegex(RuntimeError, "no disponible"):
            generar_atributos(self.version_a, research=failing_research)

        ejecucion = EjecucionAnalisis.objects.get(
            tipo=EjecucionAnalisis.Tipo.ATRIBUTOS
        )
        self.assertEqual(ejecucion.estado, EjecucionAnalisis.Estado.FALLIDA)
        self.assertIn("RuntimeError", ejecucion.detalle_fallo)
        self.assertIn("no disponible", ejecucion.detalle_fallo)
        self.assertFalse(ejecucion.revisiones.exists())
        self.assertFalse(ejecucion.atributos_candidatos.exists())
        self.assertFalse(ejecucion.aseveraciones.exists())
        self.assertFalse(Declaracion.objects.exists())
        self.assertFalse(Hipotesis.objects.exists())


class AtributosTenantTests(AtributosFixtureTestCase):
    def test_company_b_cannot_read_or_change_company_a_records(self):
        self.publicar_composicion()
        self.crear_norma()
        generar_atributos(
            self.version_a, research=lambda _question: "¿Cuál es el mecanismo?"
        )
        records = (
            (
                AtributoCandidato,
                AtributoCandidato.objects.get(nombre="Contenido de Quercetina"),
                "nombre",
            ),
            (Declaracion, Declaracion.objects.get(), "texto"),
            (Hipotesis, Hipotesis.objects.get(), "enunciado"),
        )

        for model, record, field_name in records:
            with self.subTest(model=model.__name__):
                self.assertIsInstance(model.objects, TenantManager)
                self.assertFalse(model._meta.get_field("empresa").null)
                with self.assertRaises(model.DoesNotExist):
                    model.objects.for_user(self.user_b).get(pk=record.pk)
                updated = model.objects.for_user(self.user_b).filter(
                    pk=record.pk
                ).update(**{field_name: "Cambio no autorizado"})
                self.assertEqual(updated, 0)
                record.refresh_from_db()
                self.assertNotEqual(
                    getattr(record, field_name), "Cambio no autorizado"
                )

    def test_models_reject_parent_links_from_another_company(self):
        ejecucion_a = self.create_execution(
            tipo=EjecucionAnalisis.Tipo.ATRIBUTOS
        )
        ejecucion_b = self.create_execution(
            empresa=self.empresa_b,
            version=self.version_b,
            tipo=EjecucionAnalisis.Tipo.ATRIBUTOS,
        )
        candidate_values = {
            "empresa": self.empresa_a,
            "version": self.version_a,
            "ejecucion": ejecucion_a,
            "nombre": "Contenido",
            "interes_comercial": "Interés",
            "plausibilidad": "Plausible",
            "requisitos": "Requisitos",
            "via_evidencia": "composicion",
        }
        for parent, values in (
            ("version", {**candidate_values, "version": self.version_b}),
            ("ejecucion", {**candidate_values, "ejecucion": ejecucion_b}),
        ):
            with self.subTest(model="AtributoCandidato", parent=parent):
                before = AtributoCandidato.objects.count()
                with self.assertRaisesRegex(ValueError, parent):
                    AtributoCandidato.objects.create(**values)
                self.assertEqual(AtributoCandidato.objects.count(), before)

        candidato_b = AtributoCandidato.objects.create(
            **{
                **candidate_values,
                "empresa": self.empresa_b,
                "version": self.version_b,
                "ejecucion": ejecucion_b,
            }
        )
        with self.assertRaisesRegex(ValueError, "candidato"):
            Declaracion.objects.create(
                empresa=self.empresa_a,
                candidato=candidato_b,
                texto="Declaración",
                categoria="contenido",
                via_regulatoria="Revisión regulatoria",
            )
        with self.assertRaisesRegex(ValueError, "version"):
            Hipotesis.objects.create(
                empresa=self.empresa_a,
                version=self.version_b,
                enunciado="¿Cuál es el mecanismo?",
            )


class AtributosCommandTests(AtributosFixtureTestCase):
    def test_command_runs_service_and_prints_summary_without_network(self):
        self.publicar_composicion()
        self.crear_norma()
        output = StringIO()

        call_command(
            "atributos",
            self.producto_a.pk,
            empresa=self.empresa_a.nombre,
            stdout=output,
        )

        ejecucion = EjecucionAnalisis.objects.get(
            tipo=EjecucionAnalisis.Tipo.ATRIBUTOS
        )
        summary = output.getvalue()
        self.assertIn(f"Ejecución {ejecucion.pk}", summary)
        self.assertIn("completada", summary)
        self.assertIn("Candidatos: 2", summary)
        self.assertIn("Declaraciones: 1", summary)
        self.assertIn("Hipótesis: 1", summary)
        self.assertIn("Aseveraciones: 2", summary)
        self.assertIn(
            f"Revisión: {ejecucion.revisiones.get().pk} (en_cola)", summary
        )
