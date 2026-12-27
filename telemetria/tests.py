"""Behavior tests for milestone recording and read-only analytics."""

import json
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase

from cuentas.models import Empresa
from informes.models import Aseveracion, EdicionAseveracion, EjecucionAnalisis, RevisionInforme
from productos.models import Producto, Version
from telemetria.models import HitoUso
from telemetria.services import (
    obtener_embudo,
    obtener_tasa_correccion_devolucion,
    obtener_tiempos_y_cola,
    registrar_hito,
)

Usuario = get_user_model()


class TelemetriaTestCase(TestCase):
    def setUp(self):
        self.ahora = datetime(2026, 4, 1, tzinfo=UTC)
        self.alta = datetime(2026, 1, 1, tzinfo=UTC)
        self.secuencia = 0

    def crear_empresa(self, etiqueta, *, alta=None):
        self.secuencia += 1
        empresa = Empresa.objects.create(
            nombre=f"Nombre privado {etiqueta} {self.secuencia}",
            categoria=f"Categoría privada {self.secuencia}",
        )
        if alta is not None:
            Usuario.objects.create_user(
                username=f"usuario-{self.secuencia}",
                password="secreto-de-prueba",
                empresa=empresa,
                date_joined=alta,
            )
        return empresa

    def crear_version(self, empresa, *, fecha=None):
        self.secuencia += 1
        producto = Producto.objects.create(
            nombre=f"Fórmula privada {self.secuencia}",
            categoria="alimento",
            objetivo=f"Objetivo privado {self.secuencia}",
            empresa=empresa,
        )
        return Version.objects.create(
            numero=1,
            fecha=fecha or self.alta.date(),
            producto=producto,
            empresa=empresa,
        )

    def crear_ejecucion(
        self,
        empresa,
        *,
        fecha,
        origen="cliente",
        estado="completada",
        version=None,
    ):
        ejecucion = EjecucionAnalisis.objects.create(
            empresa=empresa,
            version=version or self.crear_version(empresa),
            tipo=EjecucionAnalisis.Tipo.DIAGNOSTICO,
            estado=estado,
            origen=origen,
        )
        EjecucionAnalisis.objects.filter(pk=ejecucion.pk).update(fecha=fecha)
        ejecucion.fecha = fecha
        return ejecucion

    def crear_revision(self, ejecucion, *, estado, fecha_decision, motivo=""):
        return RevisionInforme.objects.create(
            empresa=ejecucion.empresa,
            ejecucion=ejecucion,
            estado=estado,
            fecha_decision=fecha_decision,
            motivo=motivo,
        )

    def crear_edicion(self, ejecucion, *, motivo):
        aseveracion = Aseveracion.objects.create(
            empresa=ejecucion.empresa,
            ejecucion=ejecucion,
            texto=f"TEXTO_PRIVADO_{ejecucion.pk}_{motivo}",
            procedencia="declarada",
            certeza="confirmada",
            fuente_pasaje=f"PASAJE_PRIVADO_{ejecucion.pk}",
        )
        return EdicionAseveracion.objects.create(
            empresa=ejecucion.empresa,
            aseveracion=aseveracion,
            texto_anterior=aseveracion.texto,
            texto_nuevo=f"NUEVO_TEXTO_PRIVADO_{aseveracion.pk}",
            motivo=motivo,
        )

    def crear_diagnostico_decidido(self, etiqueta, *, estado="publicada", motivo=""):
        empresa = self.crear_empresa(etiqueta, alta=self.alta)
        ejecucion = self.crear_ejecucion(empresa, fecha=self.alta + timedelta(days=1))
        self.crear_revision(
            ejecucion,
            estado=estado,
            fecha_decision=self.alta + timedelta(days=2),
            motivo=motivo,
        )
        return empresa, ejecucion

    def crear_costo(
        self,
        ejecucion,
        intento,
        costo,
        *,
        origen="cliente",
        estimado=False,
        costo_compute=Decimal("0.00"),
    ):
        from telemetria.models import IntentoCosto

        return IntentoCosto.objects.create(
            empresa=ejecucion.empresa,
            ejecucion=ejecucion,
            intento=intento,
            costo_api=costo,
            costo_compute=costo_compute,
            origen=origen,
            estimado=estimado,
        )

    def crear_trabajo(self, revision, minutos, *, origen="cliente"):
        from telemetria.models import TrabajoRevision

        return TrabajoRevision.objects.create(
            empresa=revision.empresa,
            revision=revision,
            minutos=minutos,
            origen=origen,
        )

    def crear_resolucion(self, ejecucion, tipo, elemento_id, resultado):
        from telemetria.services import registrar_resolucion_elemento

        return registrar_resolucion_elemento(
            ejecucion,
            tipo=tipo,
            elemento_id=elemento_id,
            resultado=resultado,
        )


class HitoUsoTests(TelemetriaTestCase):
    def test_registrar_hito_conserva_el_primero_e_ignora_duplicados(self):
        self.assertEqual(
            {valor for valor, _etiqueta in HitoUso.Tipo.choices},
            {"primera_vista_revision", "primera_decision", "primera_descarga_ficha"},
        )
        empresa = self.crear_empresa("hito")

        primero = registrar_hito(empresa, HitoUso.Tipo.PRIMERA_DECISION, 41)
        self.assertIsNotNone(primero)
        duplicado = registrar_hito(
            empresa,
            HitoUso.Tipo.PRIMERA_DECISION,
            41,
            origen=HitoUso.Origen.DEMO,
        )

        self.assertEqual(duplicado.pk, primero.pk)
        self.assertEqual(HitoUso.objects.count(), 1)
        primero.refresh_from_db()
        self.assertEqual(primero.origen, HitoUso.Origen.CLIENTE)


class EmbudoTests(TelemetriaTestCase):
    def test_solo_cohortes_completas_y_origen_cliente(self):
        for indice in range(3):
            empresa = self.crear_empresa(f"antigua-{indice}", alta=self.alta)
            version = self.crear_version(empresa, fecha=date(2026, 1, 2))
            self.crear_ejecucion(
                empresa,
                version=version,
                fecha=self.alta + timedelta(days=9),
            )
        for indice in range(3):
            alta_reciente = self.ahora - timedelta(days=10)
            empresa = self.crear_empresa(f"reciente-{indice}", alta=alta_reciente)
            version = self.crear_version(empresa, fecha=alta_reciente.date())
            self.crear_ejecucion(
                empresa,
                version=version,
                fecha=alta_reciente + timedelta(days=1),
            )
        for origen in ("evaluacion", "demo"):
            empresa = self.crear_empresa(origen, alta=self.alta)
            version = self.crear_version(empresa, fecha=date(2026, 1, 2))
            self.crear_ejecucion(
                empresa,
                version=version,
                fecha=self.alta + timedelta(days=9),
                origen=origen,
            )

        filas = obtener_embudo(ahora=self.ahora)

        self.assertEqual(
            filas,
            [
                {
                    "cohorte": date(2025, 12, 29),
                    "empresas": 3,
                    "con_borrador": 3,
                    "con_diagnostico_30_dias": 3,
                    "tasa_borrador": 1.0,
                    "tasa_diagnostico_30_dias": 1.0,
                }
            ],
        )


class TiemposYColaTests(TelemetriaTestCase):
    def test_calcula_mediana_cola_y_espera_de_revision(self):
        empresa_abierta = self.crear_empresa("abierta")
        self.crear_ejecucion(
            empresa_abierta,
            fecha=datetime(2026, 3, 1, tzinfo=UTC),
            estado="pendiente",
        )

        empresa_devuelta = self.crear_empresa("devuelta")
        ejecucion_devuelta = self.crear_ejecucion(
            empresa_devuelta,
            fecha=datetime(2026, 3, 10, tzinfo=UTC),
        )
        self.crear_revision(
            ejecucion_devuelta,
            estado="devuelta",
            fecha_decision=datetime(2026, 3, 12, tzinfo=UTC),
        )
        self.crear_revision(
            ejecucion_devuelta,
            estado="publicada",
            fecha_decision=datetime(2026, 3, 20, tzinfo=UTC),
        )

        empresa_publicada = self.crear_empresa("publicada")
        ejecucion_publicada = self.crear_ejecucion(
            empresa_publicada,
            fecha=datetime(2026, 3, 5, tzinfo=UTC),
        )
        self.crear_revision(
            ejecucion_publicada,
            estado="publicada",
            fecha_decision=datetime(2026, 3, 7, tzinfo=UTC),
        )

        empresa_demo = self.crear_empresa("demo-cola")
        self.crear_ejecucion(
            empresa_demo,
            fecha=datetime(2026, 2, 1, tzinfo=UTC),
            estado="pendiente",
            origen="demo",
        )

        self.assertEqual(
            obtener_tiempos_y_cola(ahora=self.ahora),
            {
                "empresas": 3,
                "mediana_horas_hasta_publicacion": 144.0,
                "solicitudes_abiertas": 1,
                "antiguedad_mediana_abiertas_horas": 744.0,
                "antiguedad_maxima_abiertas_horas": 744.0,
                "mediana_horas_espera_revision": 48.0,
            },
        )


class CorreccionDevolucionTests(TelemetriaTestCase):
    def test_separa_devoluciones_y_correcciones_cientificas_y_editoriales(self):
        self.crear_diagnostico_decidido(
            "devuelto",
            estado="devuelta",
            motivo="Fuente sin respaldo",
        )
        _, cientifico = self.crear_diagnostico_decidido("cientifico")
        self.crear_edicion(cientifico, motivo="Certeza excesiva")
        _, editorial = self.crear_diagnostico_decidido("editorial")
        self.crear_edicion(editorial, motivo="Ortografía y redacción")
        self.crear_diagnostico_decidido("limpio")

        for origen in ("evaluacion", "demo"):
            empresa = self.crear_empresa(f"excluida-{origen}")
            ejecucion = self.crear_ejecucion(
                empresa,
                fecha=self.alta,
                origen=origen,
            )
            self.crear_revision(
                ejecucion,
                estado="devuelta",
                fecha_decision=self.alta + timedelta(days=1),
            )

        self.assertEqual(
            obtener_tasa_correccion_devolucion(),
            {
                "empresas": 4,
                "informes_con_decision": 4,
                "informes_devueltos": 1,
                "informes_corregidos": 2,
                "informes_cientificos": 2,
                "informes_editoriales": 1,
                "tasa_devolucion": 0.25,
                "tasa_cientifica": 0.5,
                "tasa_editorial": 0.25,
            },
        )

    def test_denominador_cero_devuelve_tasas_nulas(self):
        for indice in range(3):
            empresa = self.crear_empresa(f"sin-decision-{indice}")
            ejecucion = self.crear_ejecucion(empresa, fecha=self.alta)
            self.crear_revision(ejecucion, estado="en_cola", fecha_decision=None)

        self.assertEqual(
            obtener_tasa_correccion_devolucion(),
            {
                "empresas": 3,
                "informes_con_decision": 0,
                "informes_devueltos": 0,
                "informes_corregidos": 0,
                "informes_cientificos": 0,
                "informes_editoriales": 0,
                "tasa_devolucion": None,
                "tasa_cientifica": None,
                "tasa_editorial": None,
            },
        )


class CostoDiagnosticoTests(TelemetriaTestCase):
    def test_ejemplo_en_papel_incluye_reintentos_y_cierre_sin_aprobacion(self):
        from telemetria.services import costo_por_diagnostico_aprobado

        _, aprobada = self.crear_diagnostico_decidido("aprobada")
        revision_aprobada = aprobada.revisiones.get()
        # A duplicate approval notice must not add another approved diagnosis.
        self.crear_revision(
            aprobada,
            estado="publicada",
            fecha_decision=self.alta + timedelta(days=3),
        )
        self.crear_costo(aprobada, 1, Decimal("4000.00"))
        self.crear_costo(aprobada, 2, Decimal("3000.00"))
        self.crear_trabajo(revision_aprobada, 20)

        _, sin_aprobacion = self.crear_diagnostico_decidido(
            "sin-aprobacion", estado="devuelta"
        )
        self.crear_costo(sin_aprobacion, 1, Decimal("3000.00"))
        self.crear_trabajo(sin_aprobacion.revisiones.get(), 10)

        self.assertEqual(
            costo_por_diagnostico_aprobado(),
            {
                "moneda": "COP",
                "solicitudes_cerradas": 2,
                "diagnosticos_aprobados": 1,
                "costo_total": Decimal("55000.00"),
                "costo_unitario": Decimal("55000.00"),
                "proporcion_estimada": 0.0,
                "importes_faltantes": 0,
            },
        )

    def test_costo_excluye_evaluacion_demo_y_reporta_estimados_y_faltantes(self):
        from telemetria.services import costo_por_diagnostico_aprobado

        _, cliente = self.crear_diagnostico_decidido("cliente")
        revision = cliente.revisiones.get()
        self.crear_costo(cliente, 1, Decimal("1000.00"), estimado=True)
        self.crear_costo(cliente, 2, Decimal("1000.00"), origen="evaluacion")
        self.crear_costo(cliente, 3, None)
        self.crear_trabajo(revision, 60)
        self.crear_trabajo(revision, 600, origen="demo")
        for origen in ("evaluacion", "demo"):
            empresa = self.crear_empresa(origen)
            ejecucion = self.crear_ejecucion(empresa, fecha=self.alta, origen=origen)
            revision_excluida = self.crear_revision(
                ejecucion,
                estado="publicada",
                fecha_decision=self.alta + timedelta(days=1),
            )
            self.crear_costo(ejecucion, 1, Decimal("999999.00"), origen=origen)
            self.crear_trabajo(revision_excluida, 999, origen=origen)

        resultado = costo_por_diagnostico_aprobado()

        self.assertEqual(resultado["solicitudes_cerradas"], 1)
        self.assertEqual(resultado["diagnosticos_aprobados"], 1)
        self.assertEqual(resultado["costo_total"], Decimal("91000.00"))
        self.assertEqual(resultado["costo_unitario"], Decimal("91000.00"))
        self.assertEqual(resultado["proporcion_estimada"], 1000 / 91000)
        self.assertEqual(resultado["importes_faltantes"], 1)
        self.assertEqual(resultado["moneda"], "COP")

    def test_costo_sin_diagnosticos_aprobados_devuelve_unidad_nula(self):
        from telemetria.services import costo_por_diagnostico_aprobado

        _, cerrada = self.crear_diagnostico_decidido("cerrada", estado="devuelta")
        self.crear_costo(cerrada, 1, Decimal("3000.00"))
        self.crear_trabajo(cerrada.revisiones.get(), 10)

        resultado = costo_por_diagnostico_aprobado()

        self.assertEqual(resultado["diagnosticos_aprobados"], 0)
        self.assertEqual(resultado["costo_total"], Decimal("18000.00"))
        self.assertIsNone(resultado["costo_unitario"])


class ReusoAcervoTests(TelemetriaTestCase):
    def test_ejemplo_en_papel_tres_compuestos_y_reintentos_no_duplican(self):
        from telemetria.services import reuso_acervo

        _, diagnostico = self.crear_diagnostico_decidido("paper")
        self.crear_resolucion(diagnostico, "compuesto", 11, "acervo")
        self.crear_resolucion(diagnostico, "compuesto", 12, "nuevo")
        # The retry updates the same element instead of adding another one.
        self.crear_resolucion(diagnostico, "compuesto", 12, "nuevo")
        self.crear_resolucion(diagnostico, "compuesto", 13, "mixto")
        self.crear_resolucion(diagnostico, "referencia", 21, "acervo")
        self.crear_resolucion(diagnostico, "referencia", 21, "acervo")
        self.crear_costo(diagnostico, 1, Decimal("1000.00"))
        self.crear_costo(diagnostico, 2, Decimal("2000.00"))
        # Three companies make the aggregate eligible without adding elements.
        self.crear_diagnostico_decidido("cohorte-2")
        self.crear_diagnostico_decidido("cohorte-3")

        resultado = reuso_acervo()

        self.assertEqual(resultado["empresas"], 3)
        self.assertEqual(resultado["diagnosticos_aprobados"], 3)
        self.assertEqual(
            resultado["compuestos"],
            {"acervo": 1, "nuevo": 1, "mixto": 1, "pendientes": 0, "tasa_reuso": 1 / 3},
        )
        self.assertEqual(resultado["referencias"]["acervo"], 1)
        self.assertEqual(resultado["referencias"]["tasa_reuso"], 1.0)
        self.assertIsNone(resultado["operaciones"]["tasa_reuso"])

    def test_reuso_excluye_evaluacion_y_demo(self):
        from telemetria.services import reuso_acervo

        for indice in range(3):
            _, ejecucion = self.crear_diagnostico_decidido(f"cliente-{indice}")
            self.crear_resolucion(ejecucion, "operacion", indice + 1, "acervo")
        for origen in ("evaluacion", "demo"):
            empresa = self.crear_empresa(origen)
            ejecucion = self.crear_ejecucion(empresa, fecha=self.alta, origen=origen)
            self.crear_revision(
                ejecucion,
                estado="publicada",
                fecha_decision=self.alta + timedelta(days=1),
            )
            self.crear_resolucion(ejecucion, "operacion", 900, "nuevo")

        resultado = reuso_acervo()

        self.assertEqual(resultado["empresas"], 3)
        self.assertEqual(resultado["operaciones"]["acervo"], 3)
        self.assertEqual(resultado["operaciones"]["nuevo"], 0)
        self.assertEqual(resultado["operaciones"]["tasa_reuso"], 1.0)

    def test_reuso_denominador_cero_y_pendientes_separados(self):
        from telemetria.services import reuso_acervo

        for indice in range(3):
            _, ejecucion = self.crear_diagnostico_decidido(f"pendiente-{indice}")
            self.crear_resolucion(ejecucion, "operacion", indice + 1, "pendiente")

        resultado = reuso_acervo()

        self.assertEqual(resultado["operaciones"]["pendientes"], 3)
        self.assertIsNone(resultado["operaciones"]["tasa_reuso"])
        self.assertIsNone(resultado["compuestos"]["tasa_reuso"])
        self.assertIsNone(resultado["referencias"]["tasa_reuso"])

    def test_reuso_suprime_cohorte_de_menos_de_tres_empresas(self):
        from telemetria.services import reuso_acervo

        for indice in range(2):
            _, ejecucion = self.crear_diagnostico_decidido(f"pequena-{indice}")
            self.crear_resolucion(ejecucion, "compuesto", indice + 1, "acervo")

        self.assertIsNone(reuso_acervo())


class TrabajoRevisionTests(TelemetriaTestCase):
    def test_registra_minutos_positivos_y_rechaza_entradas_invalidas(self):
        from telemetria.models import TrabajoRevision
        from telemetria.services import registrar_trabajo_revision

        _, ejecucion = self.crear_diagnostico_decidido("revision")
        revision = ejecucion.revisiones.get()

        trabajo = registrar_trabajo_revision(revision, 15)

        self.assertEqual(trabajo.minutos, 15)
        self.assertEqual(trabajo.empresa, revision.empresa)
        self.assertEqual(trabajo.origen, "cliente")
        for minutos in (0, -1, 1.5, True):
            with self.subTest(minutos=minutos):
                with self.assertRaises(ValueError):
                    registrar_trabajo_revision(revision, minutos)
        self.assertEqual(TrabajoRevision.objects.count(), 1)


class PrivacidadTests(TelemetriaTestCase):
    def test_suprime_desgloses_de_menos_de_tres_empresas(self):
        for indice in range(2):
            empresa = self.crear_empresa(f"pequena-{indice}", alta=self.alta)
            version = self.crear_version(empresa, fecha=self.alta.date())
            ejecucion = self.crear_ejecucion(
                empresa,
                version=version,
                fecha=self.alta + timedelta(days=1),
            )
            self.crear_revision(
                ejecucion,
                estado="publicada",
                fecha_decision=self.alta + timedelta(days=2),
            )

        self.assertEqual(obtener_embudo(ahora=self.ahora), [])
        self.assertIsNone(obtener_tiempos_y_cola(ahora=self.ahora))
        self.assertIsNone(obtener_tasa_correccion_devolucion())

    def test_la_salida_no_expone_campos_ni_textos_privados(self):
        secretos = []
        for indice in range(3):
            empresa = self.crear_empresa(f"privada-{indice}", alta=self.alta)
            secretos.extend([empresa.nombre, empresa.categoria])
            version = self.crear_version(empresa, fecha=self.alta.date())
            secretos.extend([version.producto.nombre, version.producto.objetivo])
            ejecucion = self.crear_ejecucion(
                empresa,
                version=version,
                fecha=self.alta + timedelta(days=1),
            )
            motivo = f"MOTIVO_PRIVADO_{indice}"
            self.crear_revision(
                ejecucion,
                estado="publicada",
                fecha_decision=self.alta + timedelta(days=2),
                motivo=motivo,
            )
            edicion = self.crear_edicion(ejecucion, motivo=motivo)
            secretos.extend(
                [
                    motivo,
                    edicion.aseveracion.texto,
                    edicion.aseveracion.fuente_pasaje,
                    edicion.texto_anterior,
                    edicion.texto_nuevo,
                ]
            )

        embudo = obtener_embudo(ahora=self.ahora)
        tiempos = obtener_tiempos_y_cola(ahora=self.ahora)
        correcciones = obtener_tasa_correccion_devolucion()
        self.assertEqual(
            set(embudo[0]),
            {
                "cohorte",
                "empresas",
                "con_borrador",
                "con_diagnostico_30_dias",
                "tasa_borrador",
                "tasa_diagnostico_30_dias",
            },
        )
        self.assertEqual(
            set(tiempos),
            {
                "empresas",
                "mediana_horas_hasta_publicacion",
                "solicitudes_abiertas",
                "antiguedad_mediana_abiertas_horas",
                "antiguedad_maxima_abiertas_horas",
                "mediana_horas_espera_revision",
            },
        )
        self.assertEqual(
            set(correcciones),
            {
                "empresas",
                "informes_con_decision",
                "informes_devueltos",
                "informes_corregidos",
                "informes_cientificos",
                "informes_editoriales",
                "tasa_devolucion",
                "tasa_cientifica",
                "tasa_editorial",
            },
        )
        salida = json.dumps([embudo, tiempos, correcciones], default=str)
        for secreto in secretos:
            with self.subTest(secreto=secreto):
                self.assertNotIn(secreto, salida)
