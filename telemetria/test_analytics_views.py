"""Behavior tests for the read-only PostgreSQL analytics views."""

from datetime import timedelta
from decimal import Decimal

from django.db import connection

from telemetria.models import HitoUso
from telemetria.services import (
    costo_por_diagnostico_aprobado,
    obtener_embudo,
    obtener_tasa_correccion_devolucion,
    obtener_tiempos_y_cola,
    reuso_acervo,
)
from telemetria.tests import TelemetriaTestCase


class AnalyticsViewsTests(TelemetriaTestCase):
    def rows(self, view):
        with connection.cursor() as cursor:
            cursor.execute(f"SELECT * FROM analytics.{view} ORDER BY 1")
            columns = [column[0] for column in cursor.description]
            return [dict(zip(columns, values)) for values in cursor.fetchall()]

    def row(self, view):
        rows = self.rows(view)
        self.assertEqual(len(rows), 1)
        return rows[0]

    def database_now(self):
        with connection.cursor() as cursor:
            cursor.execute("SELECT CURRENT_TIMESTAMP")
            return cursor.fetchone()[0]

    def test_views_exist_and_expose_only_allowlisted_aggregate_columns(self):
        expected = {
            "embudo": {
                "cohorte",
                "empresas",
                "con_borrador",
                "con_diagnostico_30_dias",
                "tasa_borrador",
                "tasa_diagnostico_30_dias",
            },
            "tiempos_cola": {
                "empresas",
                "mediana_horas_hasta_publicacion",
                "solicitudes_abiertas",
                "antiguedad_mediana_abiertas_horas",
                "antiguedad_maxima_abiertas_horas",
                "mediana_horas_espera_revision",
            },
            "tasa_correccion": {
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
            "costo_por_diagnostico": {
                "moneda",
                "solicitudes_cerradas",
                "diagnosticos_aprobados",
                "costo_total",
                "costo_unitario",
                "proporcion_estimada",
                "importes_faltantes",
            },
            "reuso_acervo": {
                "serie",
                "empresas",
                "diagnosticos_aprobados",
                "acervo",
                "nuevo",
                "mixto",
                "pendientes",
                "tasa_reuso",
            },
            "uso_posterior": {
                "tipo",
                "empresas",
                "hitos",
                "primer_hito",
                "ultimo_hito",
            },
        }
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT table_name, column_name, data_type
                FROM information_schema.columns
                WHERE table_schema = 'analytics' AND table_name = ANY(%s)
                ORDER BY table_name, ordinal_position
                """,
                [list(expected)],
            )
            actual_rows = cursor.fetchall()

        actual = {view: set() for view in expected}
        text_columns = set()
        for view, column, data_type in actual_rows:
            actual[view].add(column)
            if data_type in {"text", "character varying", "character"}:
                text_columns.add((view, column))
        self.assertEqual(actual, expected)
        self.assertEqual(
            text_columns,
            {
                ("costo_por_diagnostico", "moneda"),
                ("reuso_acervo", "serie"),
                ("uso_posterior", "tipo"),
            },
        )

    def test_embudo_matches_service_and_excludes_incomplete_and_non_client_cohorts(self):
        ahora = self.database_now()
        alta = ahora - timedelta(days=60)
        for indice in range(3):
            empresa = self.crear_empresa(f"vista-antigua-{indice}", alta=alta)
            version = self.crear_version(empresa, fecha=(alta + timedelta(days=1)).date())
            self.crear_ejecucion(
                empresa,
                version=version,
                fecha=alta + timedelta(days=9),
            )
        for indice in range(3):
            alta_reciente = ahora - timedelta(days=10)
            empresa = self.crear_empresa(f"vista-reciente-{indice}", alta=alta_reciente)
            self.crear_ejecucion(empresa, fecha=alta_reciente + timedelta(days=1))
        for origen in ("evaluacion", "demo"):
            empresa = self.crear_empresa(f"vista-{origen}", alta=alta)
            self.crear_ejecucion(empresa, fecha=alta + timedelta(days=1), origen=origen)

        expected = obtener_embudo(ahora=ahora)
        actual = self.rows("embudo")

        self.assertEqual(len(actual), len(expected))
        for view_row, service_row in zip(actual, expected):
            self.assertEqual(view_row["cohorte"], service_row["cohorte"])
            for field in ("empresas", "con_borrador", "con_diagnostico_30_dias"):
                self.assertEqual(view_row[field], service_row[field])
            for field in ("tasa_borrador", "tasa_diagnostico_30_dias"):
                self.assertEqual(float(view_row[field]), service_row[field])

    def test_tiempos_cola_matches_service(self):
        ahora = self.database_now()
        empresa_abierta = self.crear_empresa("vista-abierta")
        self.crear_ejecucion(
            empresa_abierta,
            fecha=ahora - timedelta(days=31),
            estado="pendiente",
        )
        empresa_devuelta = self.crear_empresa("vista-devuelta")
        ejecucion_devuelta = self.crear_ejecucion(
            empresa_devuelta,
            fecha=ahora - timedelta(days=22),
        )
        self.crear_revision(
            ejecucion_devuelta,
            estado="devuelta",
            fecha_decision=ahora - timedelta(days=20),
        )
        self.crear_revision(
            ejecucion_devuelta,
            estado="publicada",
            fecha_decision=ahora - timedelta(days=12),
        )
        empresa_publicada = self.crear_empresa("vista-publicada")
        ejecucion_publicada = self.crear_ejecucion(
            empresa_publicada,
            fecha=ahora - timedelta(days=27),
        )
        self.crear_revision(
            ejecucion_publicada,
            estado="publicada",
            fecha_decision=ahora - timedelta(days=25),
        )
        empresa_demo = self.crear_empresa("vista-cola-demo")
        self.crear_ejecucion(
            empresa_demo,
            fecha=ahora - timedelta(days=100),
            estado="pendiente",
            origen="demo",
        )

        expected = obtener_tiempos_y_cola(ahora=ahora)
        actual = self.row("tiempos_cola")

        self.assertEqual(actual, expected)

    def test_tasa_correccion_matches_service_without_exposing_motives(self):
        self.crear_diagnostico_decidido(
            "vista-devuelto",
            estado="devuelta",
            motivo="Fuente sin respaldo PRIVADA",
        )
        _, cientifico = self.crear_diagnostico_decidido("vista-cientifico")
        self.crear_edicion(cientifico, motivo="Certeza excesiva PRIVADA")
        _, editorial = self.crear_diagnostico_decidido("vista-editorial")
        self.crear_edicion(editorial, motivo="Ortografía y redacción PRIVADA")
        self.crear_diagnostico_decidido("vista-limpio")
        for origen in ("evaluacion", "demo"):
            empresa = self.crear_empresa(f"vista-correccion-{origen}")
            ejecucion = self.crear_ejecucion(empresa, fecha=self.alta, origen=origen)
            self.crear_revision(
                ejecucion,
                estado="devuelta",
                fecha_decision=self.alta + timedelta(days=1),
                motivo="MOTIVO_PRIVADO_EXCLUIDO",
            )

        expected = obtener_tasa_correccion_devolucion()
        actual = self.row("tasa_correccion")

        for field, value in expected.items():
            if field.startswith("tasa_"):
                self.assertEqual(float(actual[field]), value)
            else:
                self.assertEqual(actual[field], value)
        self.assertNotIn("motivo", actual)

    def test_costo_view_matches_paper_example_and_service(self):
        _, aprobada = self.crear_diagnostico_decidido("vista-papel-aprobada")
        revision_aprobada = aprobada.revisiones.get()
        self.crear_revision(
            aprobada,
            estado="publicada",
            fecha_decision=self.alta + timedelta(days=3),
        )
        self.crear_costo(aprobada, 1, Decimal("4000.00"))
        self.crear_costo(aprobada, 2, Decimal("3000.00"))
        self.crear_trabajo(revision_aprobada, 20)
        _, sin_aprobacion = self.crear_diagnostico_decidido(
            "vista-papel-sin-aprobacion",
            estado="devuelta",
        )
        self.crear_costo(sin_aprobacion, 1, Decimal("3000.00"))
        self.crear_trabajo(sin_aprobacion.revisiones.get(), 10)
        for origen in ("evaluacion", "demo"):
            empresa = self.crear_empresa(f"vista-costo-{origen}")
            ejecucion = self.crear_ejecucion(empresa, fecha=self.alta, origen=origen)
            revision = self.crear_revision(
                ejecucion,
                estado="publicada",
                fecha_decision=self.alta + timedelta(days=1),
            )
            self.crear_costo(ejecucion, 1, Decimal("999999.00"), origen=origen)
            self.crear_trabajo(revision, 999, origen=origen)

        expected = costo_por_diagnostico_aprobado()
        actual = self.row("costo_por_diagnostico")

        self.assertEqual(actual["solicitudes_cerradas"], 2)
        self.assertEqual(actual["diagnosticos_aprobados"], 1)
        self.assertEqual(actual["costo_total"], Decimal("55000.00"))
        self.assertEqual(actual["costo_unitario"], Decimal("55000.00"))
        self.assertEqual(actual["costo_total"], expected["costo_total"])
        self.assertEqual(actual["costo_unitario"], expected["costo_unitario"])
        self.assertEqual(actual["importes_faltantes"], expected["importes_faltantes"])
        self.assertEqual(actual["proporcion_estimada"], expected["proporcion_estimada"])

    def test_reuso_view_matches_paper_example_and_service(self):
        _, diagnostico = self.crear_diagnostico_decidido("vista-papel-reuso")
        self.crear_resolucion(diagnostico, "compuesto", 11, "acervo")
        self.crear_resolucion(diagnostico, "compuesto", 12, "nuevo")
        self.crear_resolucion(diagnostico, "compuesto", 12, "nuevo")
        self.crear_resolucion(diagnostico, "compuesto", 13, "mixto")
        self.crear_resolucion(diagnostico, "referencia", 21, "acervo")
        self.crear_resolucion(diagnostico, "referencia", 21, "acervo")
        self.crear_diagnostico_decidido("vista-reuso-cohorte-2")
        self.crear_diagnostico_decidido("vista-reuso-cohorte-3")
        for origen in ("evaluacion", "demo"):
            empresa = self.crear_empresa(f"vista-reuso-{origen}")
            ejecucion = self.crear_ejecucion(empresa, fecha=self.alta, origen=origen)
            self.crear_revision(
                ejecucion,
                estado="publicada",
                fecha_decision=self.alta + timedelta(days=1),
            )
            self.crear_resolucion(ejecucion, "compuesto", 900, "nuevo")

        expected = reuso_acervo()
        actual = {row["serie"]: row for row in self.rows("reuso_acervo")}

        self.assertEqual(set(actual), {"operaciones", "compuestos", "referencias"})
        for serie in actual:
            self.assertEqual(actual[serie]["empresas"], expected["empresas"])
            self.assertEqual(
                actual[serie]["diagnosticos_aprobados"],
                expected["diagnosticos_aprobados"],
            )
            for field in ("acervo", "nuevo", "mixto", "pendientes"):
                self.assertEqual(actual[serie][field], expected[serie][field])
            expected_rate = expected[serie]["tasa_reuso"]
            if expected_rate is None:
                self.assertIsNone(actual[serie]["tasa_reuso"])
            else:
                self.assertEqual(float(actual[serie]["tasa_reuso"]), expected_rate)
        self.assertEqual(float(actual["compuestos"]["tasa_reuso"]), 1 / 3)

    def test_uso_posterior_counts_only_client_milestones(self):
        for indice in range(3):
            empresa = self.crear_empresa(f"vista-hito-{indice}")
            for tipo in HitoUso.Tipo.values:
                HitoUso.objects.create(
                    empresa=empresa,
                    tipo=tipo,
                    referencia_id=indice + 1,
                )
        for origen in ("evaluacion", "demo"):
            empresa = self.crear_empresa(f"vista-hito-{origen}")
            for tipo in HitoUso.Tipo.values:
                HitoUso.objects.create(
                    empresa=empresa,
                    tipo=tipo,
                    referencia_id=900,
                    origen=origen,
                )

        actual = self.rows("uso_posterior")

        self.assertEqual(
            {(row["tipo"], row["empresas"], row["hitos"]) for row in actual},
            {(tipo, 3, 3) for tipo in HitoUso.Tipo.values},
        )
        for row in actual:
            self.assertIsNotNone(row["primer_hito"])
            self.assertIsNotNone(row["ultimo_hito"])

    def test_zero_denominators_return_null(self):
        for indice in range(3):
            empresa = self.crear_empresa(f"vista-cero-{indice}")
            ejecucion = self.crear_ejecucion(empresa, fecha=self.alta)
            self.crear_revision(ejecucion, estado="en_cola", fecha_decision=None)

        correccion = self.row("tasa_correccion")
        costo = self.row("costo_por_diagnostico")

        self.assertEqual(correccion["informes_con_decision"], 0)
        for field in ("tasa_devolucion", "tasa_cientifica", "tasa_editorial"):
            self.assertIsNone(correccion[field])
        self.assertEqual(costo["diagnosticos_aprobados"], 0)
        self.assertIsNone(costo["costo_unitario"])

    def test_reuso_zero_denominator_keeps_pending_separate(self):
        for indice in range(3):
            _, ejecucion = self.crear_diagnostico_decidido(f"vista-pendiente-{indice}")
            self.crear_resolucion(ejecucion, "operacion", indice + 1, "pendiente")

        actual = {row["serie"]: row for row in self.rows("reuso_acervo")}

        self.assertEqual(actual["operaciones"]["pendientes"], 3)
        for row in actual.values():
            self.assertIsNone(row["tasa_reuso"])

    def test_small_company_breakdowns_are_suppressed(self):
        ahora = self.database_now()
        alta = ahora - timedelta(days=60)
        for indice in range(2):
            empresa = self.crear_empresa(f"vista-pequena-{indice}", alta=alta)
            ejecucion = self.crear_ejecucion(empresa, fecha=alta + timedelta(days=1))
            self.crear_revision(
                ejecucion,
                estado="publicada",
                fecha_decision=alta + timedelta(days=2),
            )
            self.crear_resolucion(ejecucion, "compuesto", indice + 1, "acervo")
            for tipo in HitoUso.Tipo.values:
                HitoUso.objects.create(
                    empresa=empresa,
                    tipo=tipo,
                    referencia_id=indice + 1,
                )

        for view in (
            "embudo",
            "tiempos_cola",
            "tasa_correccion",
            "reuso_acervo",
            "uso_posterior",
        ):
            with self.subTest(view=view):
                self.assertEqual(self.rows(view), [])
