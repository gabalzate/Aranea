"""Behavior tests for the superuser-only ontology workshop (spec S3)."""

from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from cuentas.models import Empresa

from .governance import (
    evaluar_preguntas_competencia,
    guardar_concepto_borrador,
    retirar_concepto,
)
from .models import (
    Concepto,
    Contradiccion,
    PreguntaCompetencia,
    Propuesta,
    Relacion,
    Sinonimo,
    VersionOntologia,
)

Usuario = get_user_model()


class TallerOntologiaTests(TestCase):
    def setUp(self):
        self.empresa = Empresa.objects.create(nombre="DatosCol")
        self.superuser = Usuario.objects.create_superuser(
            username="revisor-ontologia",
            password="secreto-1",
            empresa=self.empresa,
        )
        self.user = Usuario.objects.create_user(
            username="empresa-ontologia",
            password="secreto-1",
            empresa=self.empresa,
        )

    @staticmethod
    def version(numero=1, estado="candidata", cambios="Cambios de prueba"):
        return VersionOntologia.objects.create(
            numero=numero, estado=estado, cambios=cambios
        )

    @staticmethod
    def concepto(version, nombre="Horneado", **kwargs):
        return Concepto.objects.create(
            nombre=nombre,
            tipo=kwargs.pop("tipo", "operacion"),
            version=version,
            **kwargs,
        )

    def test_every_taller_page_is_superuser_only(self):
        version = self.version()
        concepto = self.concepto(version)
        pages = (
            reverse("ontologia_taller"),
            reverse("ontologia_concepto", args=(concepto.pk,)),
            reverse("ontologia_propuestas"),
            reverse("ontologia_contradicciones"),
            reverse("ontologia_versiones"),
            reverse("ontologia_preguntas"),
        )

        self.client.force_login(self.user)
        for url in pages:
            with self.subTest(user="company", url=url):
                self.assertEqual(self.client.get(url).status_code, 403)

        self.client.force_login(self.superuser)
        for url in pages:
            with self.subTest(user="superuser", url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_every_taller_action_is_superuser_only_and_preserves_data(self):
        version = self.version()
        concepto = self.concepto(version)
        propuesta = Propuesta.objects.create(
            termino="Tostado",
            definicion_sugerida="Operación térmica.",
            evidencia="Evidencia agregada.",
            conceptos_cercanos="Horneado",
        )
        contradiccion = Contradiccion.objects.create(
            aseveracion_a_id=10, aseveracion_b_id=11
        )
        actions = (
            (reverse("ontologia_propuesta_aceptar", args=(propuesta.pk,)), {}),
            (
                reverse("ontologia_propuesta_fusionar", args=(propuesta.pk,)),
                {"concepto_id": concepto.pk},
            ),
            (
                reverse("ontologia_propuesta_rechazar", args=(propuesta.pk,)),
                {"motivo": "Término ambiguo."},
            ),
            (
                reverse("ontologia_contradiccion_resolver", args=(contradiccion.pk,)),
                {"resolucion": "Se conserva la aseveración 10."},
            ),
            (reverse("ontologia_concepto_retirar", args=(concepto.pk,)), {}),
            (reverse("ontologia_version_certificar", args=(version.pk,)), {}),
        )

        self.client.force_login(self.user)
        for url, data in actions:
            with self.subTest(url=url):
                self.assertEqual(self.client.post(url, data).status_code, 403)

        propuesta.refresh_from_db()
        contradiccion.refresh_from_db()
        concepto.refresh_from_db()
        version.refresh_from_db()
        self.assertEqual(propuesta.estado, Propuesta.Estado.PENDIENTE)
        self.assertEqual(contradiccion.estado, Contradiccion.Estado.ABIERTA)
        self.assertEqual(concepto.estado, Concepto.Estado.CANDIDATO)
        self.assertEqual(version.estado, VersionOntologia.Estado.CANDIDATA)

    def test_header_link_is_visible_only_to_superusers(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("home"), follow=True)
        self.assertNotContains(response, "Taller de ontología")

        self.client.force_login(self.superuser)
        response = self.client.get(reverse("home"))
        self.assertContains(response, "Taller de ontología")
        self.assertContains(response, reverse("ontologia_taller"))

    def test_hierarchy_shows_parent_and_child_concepts(self):
        version = self.version()
        padre = self.concepto(version, "Polifenol")
        self.concepto(version, "Quercetina", padre=padre)
        self.client.force_login(self.superuser)

        response = self.client.get(
            reverse("ontologia_taller"), {"version": version.pk}
        )

        self.assertContains(response, "Polifenol")
        self.assertContains(response, "Quercetina")
        self.assertContains(response, reverse("ontologia_concepto", args=(padre.pk,)))

    def test_taller_navigation_uses_cards_and_marks_current_section(self):
        self.client.force_login(self.superuser)

        response = self.client.get(reverse("ontologia_taller"))

        self.assertContains(response, 'class="taller-nav"')
        self.assertContains(response, 'class="taller-nav__link"', count=5)
        self.assertContains(
            response, 'class="taller-nav__link taller-nav__link--active"', count=1
        )
        self.assertContains(response, 'aria-current="page">Jerarquía</a>')

    def test_concept_detail_shows_definition_synonyms_relations_and_history(self):
        anterior = self.version(1, "retirada", "Primera certificación histórica")
        self.concepto(anterior, nombre_canonico_en="Baking")
        version = self.version(2)
        destino = self.concepto(version, "Transformación térmica")
        concepto = self.concepto(
            version,
            nombre_canonico_en="Baking",
            chebi_id="CHEBI:12345",
            foodon_id="FOODON:0001",
            po2_id="PO2:0001",
        )
        Sinonimo.objects.create(concepto=concepto, termino="Hornear")
        Relacion.objects.create(
            concepto_origen=concepto,
            concepto_destino=destino,
            tipo="es_una",
            version=version,
        )
        Propuesta.objects.create(
            termino=concepto.nombre,
            definicion_sugerida="Aplicación controlada de calor seco.",
            evidencia="Evidencia revisada.",
            conceptos_cercanos="Tostado",
            estado=Propuesta.Estado.ACEPTADA,
        )
        self.client.force_login(self.superuser)

        response = self.client.get(reverse("ontologia_concepto", args=(concepto.pk,)))

        self.assertContains(response, "Aplicación controlada de calor seco.")
        self.assertContains(response, "Hornear")
        self.assertContains(response, "Baking")
        self.assertContains(response, "Transformación térmica")
        self.assertContains(response, "es_una")
        self.assertContains(response, "CHEBI:12345")
        self.assertContains(response, "Primera certificación histórica")
        self.assertContains(response, "Candidata")
        self.assertContains(response, 'class="panel concepto-ficha"')
        self.assertContains(response, 'class="dl-grid concepto-ficha__grid"')
        self.assertContains(response, 'class="concepto-identificadores"')
        self.assertContains(response, 'class="panel concepto-panel"', count=2)
        self.assertContains(response, 'class="record-list concepto-relaciones"')
        self.assertContains(
            response,
            reverse("ontologia_concepto_retirar", args=(concepto.pk,)),
        )
        self.assertContains(response, 'class="button--danger"')

    def test_proposals_queue_shows_appearance_counts_and_nearest_concepts(self):
        Propuesta.objects.create(
            termino="Tostado",
            definicion_sugerida="Calentamiento seco.",
            evidencia="Tres observaciones revisadas.",
            conceptos_cercanos="Horneado, operación térmica",
            contador_apariciones=4,
            productos_distintos=2,
        )
        self.client.force_login(self.superuser)

        response = self.client.get(reverse("ontologia_propuestas"))

        self.assertContains(response, "Tostado")
        self.assertContains(response, "4 apariciones")
        self.assertContains(response, "2 productos")
        self.assertContains(response, "Horneado, operación térmica")
        self.assertContains(response, "Tres observaciones revisadas.")

    def test_accepting_a_proposal_calls_governance_and_changes_estado(self):
        propuesta = Propuesta.objects.create(
            termino="Tostado",
            definicion_sugerida="Calentamiento seco.",
            evidencia="Evidencia revisada.",
            conceptos_cercanos="Horneado",
        )
        self.client.force_login(self.superuser)

        with patch(
            "ontologia.views.guardar_concepto_borrador",
            wraps=guardar_concepto_borrador,
        ) as save_draft:
            response = self.client.post(
                reverse("ontologia_propuesta_aceptar", args=(propuesta.pk,)),
                {"tipo": "operacion", "nombre_canonico_en": "Roasting"},
            )

        self.assertRedirects(response, reverse("ontologia_propuestas"))
        save_draft.assert_called_once()
        self.assertEqual(save_draft.call_args.kwargs["nombre"], "Tostado")
        propuesta.refresh_from_db()
        self.assertEqual(propuesta.estado, Propuesta.Estado.ACEPTADA)
        concepto = Concepto.objects.get(nombre="Tostado")
        self.assertEqual(concepto.version.estado, VersionOntologia.Estado.CANDIDATA)
        self.assertEqual(concepto.nombre_canonico_en, "Roasting")

    def test_fusing_a_proposal_adds_a_draft_synonym(self):
        activa = self.version(1, "activa")
        original = self.concepto(activa, estado=Concepto.Estado.ACTIVO)
        propuesta = Propuesta.objects.create(
            termino="Hornear",
            definicion_sugerida="Sinónimo de horneado.",
            evidencia="Evidencia revisada.",
            conceptos_cercanos="Horneado",
        )
        self.client.force_login(self.superuser)

        response = self.client.post(
            reverse("ontologia_propuesta_fusionar", args=(propuesta.pk,)),
            {"concepto_id": original.pk},
        )

        self.assertRedirects(response, reverse("ontologia_propuestas"))
        propuesta.refresh_from_db()
        self.assertEqual(propuesta.estado, Propuesta.Estado.FUSIONADA)
        borrador = Concepto.objects.exclude(pk=original.pk).get(nombre="Horneado")
        self.assertEqual(borrador.version.estado, VersionOntologia.Estado.CANDIDATA)
        self.assertTrue(borrador.sinonimos.filter(termino="Hornear").exists())
        original.refresh_from_db()
        self.assertEqual(original.version, activa)
        self.assertFalse(original.sinonimos.exists())

    def test_rejecting_a_proposal_requires_and_records_a_reason(self):
        propuesta = Propuesta.objects.create(
            termino="Término ambiguo",
            definicion_sugerida="Sin precisión.",
            evidencia="Evidencia insuficiente.",
            conceptos_cercanos="Ninguno",
        )
        self.client.force_login(self.superuser)
        url = reverse("ontologia_propuesta_rechazar", args=(propuesta.pk,))

        self.client.post(url, {"motivo": ""})
        propuesta.refresh_from_db()
        self.assertEqual(propuesta.estado, Propuesta.Estado.PENDIENTE)

        self.client.post(url, {"motivo": "No tiene una definición verificable."})
        propuesta.refresh_from_db()
        self.assertEqual(propuesta.estado, Propuesta.Estado.RECHAZADA)
        self.assertEqual(propuesta.motivo, "No tiene una definición verificable.")

    def test_resolving_a_contradiction_records_the_resolution(self):
        contradiccion = Contradiccion.objects.create(
            aseveracion_a_id=10, aseveracion_b_id=11
        )
        self.client.force_login(self.superuser)

        response = self.client.post(
            reverse("ontologia_contradiccion_resolver", args=(contradiccion.pk,)),
            {"resolucion": "Se conserva la aseveración 10 por su fuente directa."},
        )

        self.assertRedirects(response, reverse("ontologia_contradicciones"))
        contradiccion.refresh_from_db()
        self.assertEqual(contradiccion.estado, Contradiccion.Estado.RESUELTA)
        self.assertEqual(
            contradiccion.resolucion,
            "Se conserva la aseveración 10 por su fuente directa.",
        )

    def test_retiring_a_concept_calls_governance_and_preserves_the_row(self):
        version = self.version()
        concepto = self.concepto(version)
        self.client.force_login(self.superuser)

        with patch(
            "ontologia.views.retirar_concepto", wraps=retirar_concepto
        ) as retire:
            response = self.client.post(
                reverse("ontologia_concepto_retirar", args=(concepto.pk,))
            )

        self.assertRedirects(
            response, reverse("ontologia_concepto", args=(concepto.pk,))
        )
        retire.assert_called_once()
        concepto.refresh_from_db()
        self.assertEqual(concepto.estado, Concepto.Estado.RETIRADO)
        self.assertTrue(Concepto.objects.filter(pk=concepto.pk).exists())

    def test_certifying_a_routine_version_activates_it(self):
        activa = self.version(1, "activa")
        candidata = self.version(2)
        concepto = self.concepto(candidata)
        self.client.force_login(self.superuser)

        response = self.client.post(
            reverse("ontologia_version_certificar", args=(candidata.pk,)),
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        candidata.refresh_from_db()
        activa.refresh_from_db()
        concepto.refresh_from_db()
        self.assertEqual(candidata.estado, VersionOntologia.Estado.ACTIVA)
        self.assertEqual(activa.estado, VersionOntologia.Estado.RETIRADA)
        self.assertEqual(concepto.estado, Concepto.Estado.ACTIVO)
        self.assertEqual(list(candidata.revisores.all()), [self.superuser])
        self.assertContains(response, "Versión certificada y activada.")

    def test_sensitive_certification_surfaces_second_reviewer_error(self):
        self.client.force_login(self.superuser)
        for numero, tipo in ((1, "diana"), (2, "norma")):
            with self.subTest(tipo=tipo):
                candidata = self.version(numero)
                self.concepto(candidata, f"Concepto {tipo}", tipo=tipo)

                response = self.client.post(
                    reverse("ontologia_version_certificar", args=(candidata.pk,)),
                    follow=True,
                )

                self.assertEqual(response.status_code, 200)
                self.assertContains(
                    response,
                    "Los cambios en dianas o normas requieren un segundo revisor "
                    "distinto.",
                )
                candidata.refresh_from_db()
                self.assertEqual(
                    candidata.estado, VersionOntologia.Estado.CANDIDATA
                )
                self.assertEqual(candidata.revisores.count(), 0)

    def test_versions_diff_shows_added_merged_renamed_and_retired_concepts(self):
        anterior = self.version(1, "activa")
        self.concepto(anterior, "Horneado", nombre_canonico_en="Baking")
        retirado = self.concepto(
            anterior, "Concepto anterior", nombre_canonico_en="Retired concept"
        )
        nueva = self.version(2)
        renombrado = self.concepto(
            nueva, "Horneado en seco", nombre_canonico_en="Baking"
        )
        añadido = self.concepto(
            nueva, "Concepto añadido", nombre_canonico_en="Added concept"
        )
        Relacion.objects.create(
            concepto_origen=añadido,
            concepto_destino=renombrado,
            tipo="fusionado_con",
            version=nueva,
        )
        self.client.force_login(self.superuser)

        response = self.client.get(
            reverse("ontologia_versiones"),
            {"anterior": anterior.pk, "nueva": nueva.pk},
        )

        self.assertContains(response, "Añadidos")
        self.assertContains(response, "Concepto añadido")
        self.assertContains(response, "Retirados")
        self.assertContains(response, retirado.nombre)
        self.assertContains(response, "Renombrados")
        self.assertContains(response, "Horneado en seco")
        self.assertContains(response, "Fusionados")
        self.assertContains(response, "fusionado_con")

    def test_competency_runner_uses_governance_evaluator(self):
        candidata = self.version()
        pregunta = PreguntaCompetencia.objects.create(
            pregunta="¿Qué compuestos sobreviven al horneado?",
            respuesta_esperada="Quercetina",
        )
        self.client.force_login(self.superuser)

        with patch(
            "ontologia.views.evaluar_preguntas_competencia",
            wraps=evaluar_preguntas_competencia,
        ) as evaluate:
            response = self.client.get(
                reverse("ontologia_preguntas"), {"version": candidata.pk}
            )

        self.assertEqual(response.status_code, 200)
        evaluate.assert_called_once()
        self.assertEqual(evaluate.call_args.args[0], candidata)
        self.assertContains(response, pregunta.pregunta)
        self.assertContains(response, "Quercetina")
        self.assertContains(response, "Superada")
