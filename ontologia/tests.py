"""Behavior tests for the shared structured acervo (specs S1 and S2)."""

from datetime import date
from decimal import Decimal

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse

from cuentas.managers import TenantManager
from cuentas.models import Empresa

from .models import (
    CajaBusqueda,
    Compuesto,
    ControlRedocking,
    Diana,
    Estructura3D,
    EstructuraDiana,
    FamiliaCompuesto,
    MetodoCribado,
    MotivoExclusion,
    NormaAplicable,
    OrigenCompuesto,
    ParametroRango,
    Referencia,
    TipoOperacion,
    TransformacionCompuesto,
)

Usuario = get_user_model()

ACERVO_MODELS = (
    TipoOperacion,
    Compuesto,
    FamiliaCompuesto,
    Estructura3D,
    OrigenCompuesto,
    TransformacionCompuesto,
    Diana,
    EstructuraDiana,
    CajaBusqueda,
    ControlRedocking,
    MetodoCribado,
    MotivoExclusion,
    NormaAplicable,
    Referencia,
    ParametroRango,
)


class AcervoPersistenceTests(TestCase):
    def assert_persisted(self, obj, **expected):
        obj.refresh_from_db()
        for field, value in expected.items():
            with self.subTest(model=type(obj).__name__, field=field):
                self.assertEqual(getattr(obj, field), value)
        self.assertTrue(str(obj))

    def test_chemistry_models_create_and_persist_their_key_fields(self):
        tipo = TipoOperacion.objects.create(
            nombre="Horneado",
            efectos_esperados="Cambios térmicos en la matriz.",
            parametros_descriptivos="Temperatura y tiempo.",
        )
        compuesto = Compuesto.objects.create(
            nombre="Quercetina",
            pubchem_id="5280343",
            smiles="C1=CC=C(C=C1)O",
            masa=Decimal("302.236000"),
            torsiones=4,
        )
        familia = FamiliaCompuesto.objects.create(
            nombre="Flavonoides",
            criterio_pertenencia="Estructura de flavonoide.",
        )
        familia.compuestos.add(compuesto)
        estructura = Estructura3D.objects.create(
            compuesto=compuesto,
            fuente="PubChem",
            metodo_obtencion="Optimización molecular",
            estado_verificacion=Estructura3D.EstadoVerificacion.VERIFICADA,
        )
        origen = OrigenCompuesto.objects.create(
            nombre="Química térmica",
            condiciones_necesarias="Calor seco durante el horneado.",
        )
        destino = Compuesto.objects.create(nombre="Derivado de quercetina")
        transformacion = TransformacionCompuesto.objects.create(
            tipo=TransformacionCompuesto.Tipo.TRANSFORMA,
            condiciones="150 °C durante 50 minutos.",
            compuesto_origen=compuesto,
            compuesto_destino=destino,
        )

        self.assert_persisted(
            tipo,
            nombre="Horneado",
            efectos_esperados="Cambios térmicos en la matriz.",
            parametros_descriptivos="Temperatura y tiempo.",
        )
        self.assert_persisted(
            compuesto,
            nombre="Quercetina",
            pubchem_id="5280343",
            smiles="C1=CC=C(C=C1)O",
            masa=Decimal("302.236000"),
            torsiones=4,
        )
        self.assert_persisted(
            familia,
            nombre="Flavonoides",
            criterio_pertenencia="Estructura de flavonoide.",
        )
        self.assertEqual(list(familia.compuestos.all()), [compuesto])
        self.assert_persisted(
            estructura,
            compuesto=compuesto,
            fuente="PubChem",
            metodo_obtencion="Optimización molecular",
            estado_verificacion="verificada",
        )
        self.assert_persisted(
            origen,
            nombre="Química térmica",
            condiciones_necesarias="Calor seco durante el horneado.",
        )
        self.assert_persisted(
            transformacion,
            tipo="transforma",
            condiciones="150 °C durante 50 minutos.",
            compuesto_origen=compuesto,
            compuesto_destino=destino,
        )

    def test_target_and_screening_models_create_and_persist_their_key_fields(self):
        diana = Diana.objects.create(
            nombre="Diana enzimática",
            funcion="Catálisis enzimática.",
            compartimento="Citoplasma",
            motivo_eleccion="Relevancia mecanística.",
        )
        estructura = EstructuraDiana.objects.create(
            diana=diana,
            pdb_id="1ABC",
            resolucion=Decimal("1.800"),
            ligando_cocristalizado="Ligando de referencia",
            cofactores_retirados="Aguas y cofactores no esenciales",
        )
        caja = CajaBusqueda.objects.create(
            estructura=estructura,
            centro={"x": 1.0, "y": 2.0, "z": 3.0},
            lado=Decimal("20.000"),
            regla_aplicada="Centrada en el ligando cocristalizado.",
        )
        control = ControlRedocking.objects.create(
            estructura=estructura,
            rmsd=Decimal("0.8500"),
            veredicto=ControlRedocking.Veredicto.ACIERTA_PRIMERA,
            acierta_primera_propuesta=True,
        )
        metodo = MetodoCribado.objects.create(
            software="AutoDock Vina",
            version="1.2.5",
            funciones_puntuacion="Vina y Vinardo.",
            criterio_empate="Menor energía y mejor control.",
            lectura_por_estratos="Comparación por estratos de masa.",
        )
        motivo = MotivoExclusion.objects.create(
            tipo="Formación fuera del producto",
            explicacion="Se forma en el colon humano, no en el alimento.",
        )

        self.assert_persisted(
            diana,
            nombre="Diana enzimática",
            funcion="Catálisis enzimática.",
            compartimento="Citoplasma",
            motivo_eleccion="Relevancia mecanística.",
        )
        self.assert_persisted(
            estructura,
            diana=diana,
            pdb_id="1ABC",
            resolucion=Decimal("1.800"),
            ligando_cocristalizado="Ligando de referencia",
            cofactores_retirados="Aguas y cofactores no esenciales",
        )
        self.assert_persisted(
            caja,
            estructura=estructura,
            centro={"x": 1.0, "y": 2.0, "z": 3.0},
            lado=Decimal("20.000"),
            regla_aplicada="Centrada en el ligando cocristalizado.",
        )
        self.assert_persisted(
            control,
            estructura=estructura,
            rmsd=Decimal("0.8500"),
            veredicto="acierta_primera",
            acierta_primera_propuesta=True,
        )
        self.assert_persisted(
            metodo,
            software="AutoDock Vina",
            version="1.2.5",
            funciones_puntuacion="Vina y Vinardo.",
            criterio_empate="Menor energía y mejor control.",
            lectura_por_estratos="Comparación por estratos de masa.",
        )
        self.assert_persisted(
            motivo,
            tipo="Formación fuera del producto",
            explicacion="Se forma en el colon humano, no en el alimento.",
        )

    def test_evidence_models_create_and_persist_their_key_fields(self):
        norma = NormaAplicable.objects.create(
            norma="Resolución 810",
            articulo="Artículo 15",
            condicion="Declaración respaldada por análisis.",
            umbral="Contenido mínimo por porción.",
            tarifa="Según tabla vigente.",
        )
        referencia = Referencia.objects.create(
            doi="10.1000/ejemplo",
            pmid="12345678",
            identificador_oficial="INVIMA-2026-01",
            edicion="Segunda",
            cita="Autor et al. Estudio de referencia.",
            estado_verificacion=Referencia.EstadoVerificacion.PENDIENTE,
        )
        parametro = ParametroRango.objects.create(
            nombre_parametro="Temperatura",
            unidad="°C",
            valor_min=Decimal("140.000000"),
            valor_max=Decimal("160.000000"),
            fuente="Bibliografía verificada",
            vigencia=date(2026, 12, 31),
            condiciones_aplicacion="Horneado en seco.",
        )

        self.assert_persisted(
            norma,
            norma="Resolución 810",
            articulo="Artículo 15",
            condicion="Declaración respaldada por análisis.",
            umbral="Contenido mínimo por porción.",
            tarifa="Según tabla vigente.",
        )
        self.assert_persisted(
            referencia,
            doi="10.1000/ejemplo",
            pmid="12345678",
            identificador_oficial="INVIMA-2026-01",
            edicion="Segunda",
            cita="Autor et al. Estudio de referencia.",
            estado_verificacion="pendiente",
        )
        self.assert_persisted(
            parametro,
            nombre_parametro="Temperatura",
            unidad="°C",
            valor_min=Decimal("140.000000"),
            valor_max=Decimal("160.000000"),
            fuente="Bibliografía verificada",
            vigencia=date(2026, 12, 31),
            condiciones_aplicacion="Horneado en seco.",
            aprobado=False,
        )


class ControlledVocabularyTests(TestCase):
    def test_control_redocking_has_exactly_the_three_ontology_verdicts(self):
        expected = ["acierta_primera", "posicion_no_primera", "no_reproduce"]
        self.assertEqual(ControlRedocking.Veredicto.values, expected)
        field = ControlRedocking._meta.get_field("veredicto")
        self.assertEqual([value for value, _label in field.choices], expected)

    def test_transformacion_compuesto_has_exactly_the_five_ontology_types(self):
        expected = ["conserva", "pierde", "transforma", "concentra", "genera"]
        self.assertEqual(TransformacionCompuesto.Tipo.values, expected)
        field = TransformacionCompuesto._meta.get_field("tipo")
        self.assertEqual([value for value, _label in field.choices], expected)


class SharedAcervoTests(TestCase):
    def test_models_have_no_empresa_and_use_unscoped_default_managers(self):
        expected_fields = {
            TipoOperacion: {"nombre", "efectos_esperados", "parametros_descriptivos"},
            Compuesto: {"nombre", "pubchem_id", "smiles", "masa", "torsiones"},
            FamiliaCompuesto: {"nombre", "criterio_pertenencia", "compuestos"},
            Estructura3D: {
                "compuesto",
                "fuente",
                "metodo_obtencion",
                "estado_verificacion",
            },
            OrigenCompuesto: {"nombre", "condiciones_necesarias"},
            TransformacionCompuesto: {
                "tipo",
                "condiciones",
                "compuesto_origen",
                "compuesto_destino",
            },
            Diana: {"nombre", "funcion", "compartimento", "motivo_eleccion"},
            EstructuraDiana: {
                "diana",
                "pdb_id",
                "resolucion",
                "ligando_cocristalizado",
                "cofactores_retirados",
            },
            CajaBusqueda: {"estructura", "centro", "lado", "regla_aplicada"},
            ControlRedocking: {
                "estructura",
                "rmsd",
                "veredicto",
                "acierta_primera_propuesta",
            },
            MetodoCribado: {
                "software",
                "version",
                "funciones_puntuacion",
                "criterio_empate",
                "lectura_por_estratos",
            },
            MotivoExclusion: {"tipo", "explicacion"},
            NormaAplicable: {"norma", "articulo", "condicion", "umbral", "tarifa"},
            Referencia: {
                "doi",
                "pmid",
                "identificador_oficial",
                "edicion",
                "cita",
                "estado_verificacion",
            },
            ParametroRango: {
                "nombre_parametro",
                "unidad",
                "valor_min",
                "valor_max",
                "fuente",
                "vigencia",
                "condiciones_aplicacion",
                "aprobado",
            },
        }
        for model in ACERVO_MODELS:
            with self.subTest(model=model.__name__):
                fields = {field.name for field in model._meta.get_fields()}
                self.assertNotIn("empresa", fields)
                self.assertNotIsInstance(model.objects, TenantManager)
                self.assertTrue(expected_fields[model].issubset(fields))

        Compuesto.objects.create(nombre="Compuesto común A")
        Compuesto.objects.create(nombre="Compuesto común B")
        self.assertEqual(
            set(Compuesto.objects.all().values_list("nombre", flat=True)),
            {"Compuesto común A", "Compuesto común B"},
        )


class AcervoAdminAccessTests(TestCase):
    def setUp(self):
        self.empresa = Empresa.objects.create(nombre="DatosCol")

    def test_non_superuser_staff_with_view_permissions_gets_403(self):
        staff = Usuario.objects.create_user(
            username="staff-acervo",
            password="secreto-1",
            empresa=self.empresa,
            is_staff=True,
        )
        permissions = Permission.objects.filter(
            content_type__app_label="ontologia", codename__startswith="view_"
        )
        staff.user_permissions.add(*permissions)
        self.client.force_login(staff)

        for model in ACERVO_MODELS:
            with self.subTest(model=model.__name__):
                url = reverse(
                    f"admin:ontologia_{model._meta.model_name}_changelist"
                )
                self.assertEqual(self.client.get(url).status_code, 403)

    def test_superuser_can_access_every_acervo_changelist(self):
        superuser = Usuario.objects.create_superuser(
            username="datoscol", password="secreto-1", empresa=self.empresa
        )
        self.client.force_login(superuser)

        for model in ACERVO_MODELS:
            with self.subTest(model=model.__name__):
                self.assertIn(model, admin.site._registry)
                url = reverse(
                    f"admin:ontologia_{model._meta.model_name}_changelist"
                )
                self.assertEqual(self.client.get(url).status_code, 200)
