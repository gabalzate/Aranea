"""Behavior tests for dynamic ontology governance (specs S3 and S4)."""

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from cuentas.managers import TenantManager
from cuentas.models import Empresa

from .governance import (
    ErrorCertificacion,
    certificar_version,
    guardar_concepto_borrador,
    guardar_relacion_borrador,
    obtener_o_crear_version_candidata,
    registrar_aparicion,
    retirar_concepto,
)
from .models import (
    AparicionPropuesta,
    Concepto,
    Contradiccion,
    PreguntaCompetencia,
    Propuesta,
    Relacion,
    Sinonimo,
    VersionOntologia,
)

Usuario = get_user_model()

DYNAMIC_ONTOLOGY_MODELS = (
    VersionOntologia,
    Concepto,
    Sinonimo,
    Relacion,
    Propuesta,
    Contradiccion,
    PreguntaCompetencia,
)


class DynamicOntologyModelTests(TestCase):
    def test_dynamic_models_persist_the_ontology_vocabulary(self):
        version = VersionOntologia.objects.create(numero=1, cambios="Versión inicial")
        padre = Concepto.objects.create(
            nombre="Operación térmica", tipo="operacion", version=version
        )
        concepto = Concepto.objects.create(
            nombre="Horneado",
            nombre_canonico_en="Baking",
            tipo="operacion",
            version=version,
            chebi_id="CHEBI:1",
            foodon_id="FOODON:1",
            po2_id="PO2:1",
            uniprot_id="P00001",
            pdb_id="1ABC",
            padre=padre,
        )
        sinonimo = Sinonimo.objects.create(concepto=concepto, termino="Hornear")
        relacion = Relacion.objects.create(
            concepto_origen=concepto,
            concepto_destino=padre,
            tipo="es_un",
            version=version,
        )
        propuesta = Propuesta.objects.create(
            termino="Tostado",
            definicion_sugerida="Calentamiento seco de la matriz.",
            evidencia="Evidencia científica autorizada.",
            conceptos_cercanos="Horneado",
        )
        contradiccion = Contradiccion.objects.create(
            aseveracion_a_id=10, aseveracion_b_id=11
        )
        pregunta = PreguntaCompetencia.objects.create(
            pregunta="¿Qué compuestos sobreviven al horneado?",
            respuesta_esperada="Quercetina",
        )

        self.assertEqual(version.estado, "candidata")
        self.assertIsNotNone(version.fecha)
        self.assertEqual(concepto.estado, "candidato")
        self.assertEqual(concepto.padre, padre)
        self.assertEqual(sinonimo.idioma, "es")
        self.assertEqual(relacion.concepto_origen, concepto)
        self.assertEqual(propuesta.contador_apariciones, 0)
        self.assertEqual(propuesta.productos_distintos, 0)
        self.assertEqual(propuesta.estado, "pendiente")
        self.assertEqual(contradiccion.estado, "abierta")
        self.assertIn("horneado", pregunta.pregunta)
        for obj in (
            version,
            concepto,
            sinonimo,
            relacion,
            propuesta,
            contradiccion,
            pregunta,
        ):
            self.assertTrue(str(obj))

    def test_dynamic_models_are_shared_and_unscoped(self):
        for model in (*DYNAMIC_ONTOLOGY_MODELS, AparicionPropuesta):
            with self.subTest(model=model.__name__):
                fields = {field.name for field in model._meta.get_fields()}
                self.assertNotIn("empresa", fields)
                self.assertNotIsInstance(model.objects, TenantManager)


class DraftGovernanceTests(TestCase):
    def test_create_and_edit_attach_concepts_and_relations_to_candidate(self):
        activa = VersionOntologia.objects.create(
            numero=1, estado=VersionOntologia.Estado.ACTIVA, cambios="Vigente"
        )
        original = Concepto.objects.create(
            nombre="Horneado",
            tipo="operacion",
            estado=Concepto.Estado.ACTIVO,
            version=activa,
        )
        relacion_original = Relacion.objects.create(
            concepto_origen=original,
            concepto_destino=original,
            tipo="relacionado_con",
            version=activa,
        )

        candidata = obtener_o_crear_version_candidata()
        nuevo = guardar_concepto_borrador(nombre="Tostado", tipo="operacion")
        editado = guardar_concepto_borrador(original, nombre="Horneado en seco")
        relacion_nueva = guardar_relacion_borrador(
            concepto_origen=nuevo, concepto_destino=editado, tipo="refina"
        )
        relacion_editada = guardar_relacion_borrador(
            relacion_original, tipo="sinonimo_de"
        )

        self.assertEqual(candidata.estado, "candidata")
        self.assertNotEqual(candidata, activa)
        self.assertEqual(nuevo.version, candidata)
        self.assertEqual(editado.version, candidata)
        self.assertNotEqual(editado.pk, original.pk)
        self.assertEqual(editado.estado, "candidato")
        self.assertEqual(relacion_nueva.version, candidata)
        self.assertEqual(relacion_editada.version, candidata)
        self.assertNotEqual(relacion_editada.pk, relacion_original.pk)
        original.refresh_from_db()
        relacion_original.refresh_from_db()
        self.assertEqual(original.nombre, "Horneado")
        self.assertEqual(original.version, activa)
        self.assertEqual(original.estado, "activo")
        self.assertEqual(relacion_original.tipo, "relacionado_con")
        self.assertEqual(relacion_original.version, activa)
        self.assertEqual(obtener_o_crear_version_candidata(), candidata)

    def test_editing_active_concept_clones_its_synonyms(self):
        activa = VersionOntologia.objects.create(
            numero=1, estado=VersionOntologia.Estado.ACTIVA, cambios="Vigente"
        )
        original = Concepto.objects.create(
            nombre="Horneado",
            tipo="operacion",
            estado=Concepto.Estado.ACTIVO,
            version=activa,
        )
        Sinonimo.objects.create(concepto=original, termino="Hornear", idioma="es")
        Sinonimo.objects.create(concepto=original, termino="Baking", idioma="en")

        editado = guardar_concepto_borrador(original, nombre="Horneado en seco")

        self.assertNotEqual(editado.pk, original.pk)
        self.assertEqual(editado.version.estado, VersionOntologia.Estado.CANDIDATA)
        self.assertEqual(
            list(
                editado.sinonimos.order_by("termino").values_list(
                    "termino", "idioma"
                )
            ),
            [("Baking", "en"), ("Hornear", "es")],
        )
        self.assertEqual(original.sinonimos.count(), 2)

    def test_retire_sets_retirado_and_delete_preserves_active_and_retired(self):
        activa = VersionOntologia.objects.create(
            numero=1, estado="activa", cambios="Vigente"
        )
        activo = Concepto.objects.create(
            nombre="Diana vigente", tipo="diana", estado="activo", version=activa
        )
        retirado = Concepto.objects.create(
            nombre="Diana anterior", tipo="diana", estado="activo", version=activa
        )

        retirar_concepto(retirado)
        retirado.refresh_from_db()
        self.assertEqual(retirado.estado, "retirado")

        for concepto in (activo, retirado):
            with self.subTest(estado=concepto.estado):
                with self.assertRaises(ValidationError):
                    concepto.delete()
                self.assertTrue(Concepto.objects.filter(pk=concepto.pk).exists())
        with self.assertRaises(ValidationError):
            Concepto.objects.filter(pk__in=(activo.pk, retirado.pk)).delete()


class RecurrenceTests(TestCase):
    def setUp(self):
        self.propuesta = Propuesta.objects.create(
            termino="Tostado",
            definicion_sugerida="Operación térmica.",
            evidencia="Evidencia agregada.",
            conceptos_cercanos="Horneado",
        )

    def test_three_appearances_across_two_products_promote_not_before(self):
        registrar_aparicion(self.propuesta, producto_id=101)
        registrar_aparicion(self.propuesta, producto_id=101)
        self.propuesta.refresh_from_db()
        self.assertEqual(self.propuesta.contador_apariciones, 2)
        self.assertEqual(self.propuesta.productos_distintos, 1)
        self.assertEqual(self.propuesta.estado, "pendiente")

        registrar_aparicion(self.propuesta, producto_id=202)
        self.propuesta.refresh_from_db()
        self.assertEqual(self.propuesta.contador_apariciones, 3)
        self.assertEqual(self.propuesta.productos_distintos, 2)
        self.assertEqual(self.propuesta.estado, "prioritaria")

    def test_repeated_product_does_not_increase_distinct_product_count(self):
        for _ in range(3):
            registrar_aparicion(self.propuesta, producto_id=101)

        self.propuesta.refresh_from_db()
        self.assertEqual(self.propuesta.contador_apariciones, 3)
        self.assertEqual(self.propuesta.productos_distintos, 1)
        self.assertEqual(self.propuesta.estado, "pendiente")
        self.assertEqual(self.propuesta.apariciones.count(), 1)


class CertificationTests(TestCase):
    def setUp(self):
        self.empresa = Empresa.objects.create(nombre="DatosCol")
        self.revisor = Usuario.objects.create_superuser(
            username="revisor-1", password="secreto-1", empresa=self.empresa
        )
        self.segundo_revisor = Usuario.objects.create_superuser(
            username="revisor-2", password="secreto-1", empresa=self.empresa
        )
        self.activa = VersionOntologia.objects.create(
            numero=1, estado="activa", cambios="Vigente"
        )
        self.candidata = VersionOntologia.objects.create(
            numero=2, cambios="Nuevo vocabulario"
        )

    @staticmethod
    def respuesta_correcta(pregunta, version):
        return pregunta.respuesta_esperada

    def test_failed_competency_answer_blocks_certification_without_state_change(self):
        PreguntaCompetencia.objects.create(
            pregunta="¿Qué dianas pasaron redocking?",
            respuesta_esperada="Diana validada",
        )

        with self.assertRaisesMessage(ErrorCertificacion, "competencia"):
            certificar_version(
                self.candidata,
                [self.revisor],
                lambda pregunta, version: "Respuesta incorrecta",
            )

        self.candidata.refresh_from_db()
        self.activa.refresh_from_db()
        self.assertEqual(self.candidata.estado, "candidata")
        self.assertEqual(self.activa.estado, "activa")
        self.assertEqual(self.candidata.revisores.count(), 0)

    def test_empty_reviewers_block_certification_without_state_change(self):
        with self.assertRaisesMessage(
            ErrorCertificacion, "Se requiere al menos un revisor superusuario."
        ):
            certificar_version(self.candidata, [], self.respuesta_correcta)

        self.candidata.refresh_from_db()
        self.activa.refresh_from_db()
        self.assertEqual(self.candidata.estado, VersionOntologia.Estado.CANDIDATA)
        self.assertEqual(self.activa.estado, VersionOntologia.Estado.ACTIVA)
        self.assertEqual(self.candidata.revisores.count(), 0)

    def test_routine_certification_uses_one_reviewer_and_retires_previous(self):
        concepto = Concepto.objects.create(
            nombre="Horneado", tipo="operacion", version=self.candidata
        )

        certificada = certificar_version(
            self.candidata, [self.revisor], self.respuesta_correcta
        )

        self.assertEqual(certificada.estado, "activa")
        self.activa.refresh_from_db()
        concepto.refresh_from_db()
        self.assertEqual(self.activa.estado, "retirada")
        self.assertEqual(concepto.estado, "activo")
        self.assertEqual(list(certificada.revisores.all()), [self.revisor])
        self.assertEqual(
            VersionOntologia.objects.filter(estado="activa").count(), 1
        )

    def test_certification_preserves_concepts_retired_in_candidate(self):
        activo = Concepto.objects.create(
            nombre="Horneado", tipo="operacion", version=self.candidata
        )
        retirado = Concepto.objects.create(
            nombre="Tostado", tipo="operacion", version=self.candidata
        )
        retirar_concepto(retirado)

        certificada = certificar_version(
            self.candidata, [self.revisor], self.respuesta_correcta
        )

        activo.refresh_from_db()
        retirado.refresh_from_db()
        self.activa.refresh_from_db()
        self.assertEqual(certificada.estado, VersionOntologia.Estado.ACTIVA)
        self.assertEqual(activo.estado, Concepto.Estado.ACTIVO)
        self.assertEqual(retirado.estado, Concepto.Estado.RETIRADO)
        self.assertEqual(self.activa.estado, VersionOntologia.Estado.RETIRADA)
        self.assertEqual(
            VersionOntologia.objects.filter(
                estado=VersionOntologia.Estado.ACTIVA
            ).count(),
            1,
        )
        self.assertEqual(list(certificada.revisores.all()), [self.revisor])

    def test_diana_and_norma_require_a_second_distinct_reviewer(self):
        for tipo in ("diana", "norma"):
            with self.subTest(tipo=tipo):
                candidata = VersionOntologia.objects.create(
                    numero=10 if tipo == "diana" else 11,
                    cambios=f"Cambio sensible: {tipo}",
                )
                Concepto.objects.create(
                    nombre=f"Concepto {tipo}", tipo=tipo, version=candidata
                )

                for revisores in ([self.revisor], [self.revisor, self.revisor]):
                    with self.assertRaisesMessage(
                        ErrorCertificacion, "segundo revisor"
                    ):
                        certificar_version(
                            candidata, revisores, self.respuesta_correcta
                        )
                    candidata.refresh_from_db()
                    self.assertEqual(candidata.estado, "candidata")

                certificar_version(
                    candidata,
                    [self.revisor, self.segundo_revisor],
                    self.respuesta_correcta,
                )
                candidata.refresh_from_db()
                self.assertEqual(candidata.estado, "activa")
                self.assertEqual(candidata.revisores.count(), 2)

    def test_sensitive_relation_also_requires_two_reviewers(self):
        diana = Concepto.objects.create(
            nombre="Diana", tipo="diana", estado="activo", version=self.activa
        )
        operacion = Concepto.objects.create(
            nombre="Operación", tipo="operacion", version=self.candidata
        )
        Relacion.objects.create(
            concepto_origen=operacion,
            concepto_destino=diana,
            tipo="afecta_a",
            version=self.candidata,
        )

        with self.assertRaisesMessage(ErrorCertificacion, "segundo revisor"):
            certificar_version(
                self.candidata, [self.revisor], self.respuesta_correcta
            )

    def test_reviewer_must_be_a_superuser(self):
        staff = Usuario.objects.create_user(
            username="staff-ontologia",
            password="secreto-1",
            empresa=self.empresa,
            is_staff=True,
        )

        with self.assertRaisesMessage(ErrorCertificacion, "superusuario"):
            certificar_version(self.candidata, [staff], self.respuesta_correcta)

        self.candidata.refresh_from_db()
        self.assertEqual(self.candidata.estado, "candidata")
        self.assertEqual(self.activa.revisores.count(), 0)


class DynamicOntologyAdminAccessTests(TestCase):
    def setUp(self):
        self.empresa = Empresa.objects.create(nombre="DatosCol")

    def test_non_superuser_staff_with_view_permissions_gets_403(self):
        staff = Usuario.objects.create_user(
            username="staff-dinamica",
            password="secreto-1",
            empresa=self.empresa,
            is_staff=True,
        )
        permissions = Permission.objects.filter(
            content_type__app_label="ontologia",
            content_type__model__in=[
                model._meta.model_name for model in DYNAMIC_ONTOLOGY_MODELS
            ],
            codename__startswith="view_",
        )
        staff.user_permissions.add(*permissions)
        self.client.force_login(staff)

        for model in DYNAMIC_ONTOLOGY_MODELS:
            with self.subTest(model=model.__name__):
                url = reverse(
                    f"admin:ontologia_{model._meta.model_name}_changelist"
                )
                self.assertEqual(self.client.get(url).status_code, 403)

    def test_superuser_can_access_every_dynamic_ontology_changelist(self):
        superuser = Usuario.objects.create_superuser(
            username="datoscol-dinamica",
            password="secreto-1",
            empresa=self.empresa,
        )
        self.client.force_login(superuser)

        for model in DYNAMIC_ONTOLOGY_MODELS:
            with self.subTest(model=model.__name__):
                self.assertIn(model, admin.site._registry)
                url = reverse(
                    f"admin:ontologia_{model._meta.model_name}_changelist"
                )
                self.assertEqual(self.client.get(url).status_code, 200)
