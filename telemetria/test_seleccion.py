from datetime import date
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.test import TestCase

from cuentas.models import Empresa
from informes.models import EjecucionAnalisis
from investigacion.config import Settings
from productos.models import Producto, Version
from telemetria.services import registrar_costo_intento


class SeleccionTests(TestCase):
    def test_seleccion_persistente_y_opciones_sin_duplicados(self):
        from .seleccion import modelo_actual, modelos_disponibles, seleccionar_modelo

        with patch("telemetria.seleccion.get_settings", return_value=Settings(nan_model="base")):
            self.assertEqual(modelo_actual(), "base")
            self.assertEqual(modelos_disponibles(), ["base"])
            seleccionar_modelo("familia/modelo-v2.0")
            self.assertEqual(modelo_actual(), "familia/modelo-v2.0")
            seleccionar_modelo("base")
            self.assertEqual(modelo_actual(), "base")
            self.assertEqual(modelos_disponibles(), ["base", "familia/modelo-v2.0"])

    def test_no_cambia_el_modelo_con_identificadores_invalidos(self):
        from .seleccion import modelo_actual, modelos_disponibles, seleccionar_modelo

        seleccionar_modelo("prueba-1")
        opciones = modelos_disponibles()
        for nombre in ("", "a b", "https://externo", "../x", "x\n", "x" * 129,
                       Settings().nan_embedding_model):
            with self.subTest(nombre=nombre), self.assertRaises(ValidationError):
                seleccionar_modelo(nombre)
        self.assertEqual(modelo_actual(), "prueba-1")
        self.assertEqual(modelos_disponibles(), opciones)

    def test_datos_anteriores_desconocidos_y_reconciliacion(self):
        empresa = Empresa.objects.create(nombre="Prueba")
        producto = Producto.objects.create(nombre="Pan", empresa=empresa)
        version = Version.objects.create(
            producto=producto, empresa=empresa, fecha=date.today(), numero=1
        )
        ejecucion = EjecucionAnalisis.objects.create(empresa=empresa, version=version)
        intento = registrar_costo_intento(ejecucion, intento=1)
        self.assertIsNone(ejecucion.modelo_investigacion)
        campos = ("tokens_entrada", "tokens_salida", "tokens_totales", "duracion_ms", "parcial")
        self.assertEqual([getattr(intento, c) for c in campos], [None] * len(campos))
        medidas = [12, 3, 15, 1480, False]
        for campo, valor in zip(campos, medidas):
            setattr(intento, campo, valor)
        intento.save()
        registrar_costo_intento(ejecucion, intento=1, costo_api=1)
        intento.refresh_from_db()
        self.assertEqual([getattr(intento, c) for c in campos], medidas)
