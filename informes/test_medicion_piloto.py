from decimal import Decimal
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.test import TestCase

from cuentas.models import Empresa
from productos.models import Operacion

from . import models as m
from .test_registro_piloto import crear_piloto


class MedicionTests(TestCase):
    def setUp(self):
        from .medicion_piloto import MedidorPiloto, leer_mediciones
        self.medir = MedidorPiloto
        self.leer = leer_mediciones
        self.p, _ = crear_piloto()
        self.op = Operacion.objects.get(version=self.p.version)
        self.run = self.p.ejecucion
        self.run.intentos = 1
        self.run.save()

    def test_fallo_parcial_y_reintento(self):
        med = self.medir(self.run)
        with patch('informes.medicion_piloto.monotonic_ns', side_effect=[0, 2000000, 9000000, 13000000]):
            with med.etapa(self.op, 'investigador') as u:
                u.input_tokens, u.output_tokens = 10, 2
                u.details['privado'] = 1
            with self.assertRaises(RuntimeError), med.etapa(self.op, 'auditor') as u:
                u.input_tokens = 3
                raise RuntimeError('privado')
        med.registrar()
        costo = self.run.costos_intentos.get()
        self.assertEqual((costo.tokens_totales, costo.costo_api, costo.duracion_ms, costo.parcial,
                          costo.estimado), (15, Decimal('0.19'), 6, True, True))
        a, b = self.leer(self.run, empresa_id=self.p.empresa_id)
        self.assertEqual((a.parcial, a.costo_cop, b.fallo, b.duracion_ms), (False, Decimal('0.16'), True, 4))
        self.assertNotIn('privado', repr(med.detalles))
        with self.assertRaises(ValidationError):
            a.save()
        with self.assertRaises(ValidationError):
            b.delete()
        with self.assertRaises(ValidationError):
            med.registrar()
        self.run.intentos = 2
        self.run.save()
        otro = self.medir(self.run)
        with otro.etapa(self.op, 'redactor'):
            pass
        otro.registrar()
        segundo = self.run.costos_intentos.get(intento=2)
        self.assertEqual((segundo.tokens_totales, segundo.costo_api, segundo.parcial), (0, 0, False))
        self.assertEqual(self.p.mediciones.count(), 3)

    def test_sin_datos_y_atomicidad(self):
        med = self.medir(self.run)
        with med.etapa(self.op, 'investigador') as u:
            u.requests = 1
        with self.assertRaises(ValidationError), med.etapa(self.op, 'investigador'):
            self.fail()
        with patch('informes.medicion_piloto.registrar_costo_intento', side_effect=RuntimeError), self.assertRaises(RuntimeError):
            med.registrar()
        self.assertFalse(self.p.mediciones.exists())
        med.registrar()
        for row in (self.p.mediciones.get(), self.run.costos_intentos.get()):
            self.assertIsNone(row.tokens_totales)
            self.assertTrue(row.parcial)
        self.assertIsNone(self.run.costos_intentos.get().costo_api)

    def test_ambito_y_cierre(self):
        otra, _ = crear_piloto(Empresa.objects.create(nombre='Otra empresa sintética'))
        with self.assertRaises(ValidationError):
            self.medir(otra.ejecucion)
        med = self.medir(self.run)
        with self.assertRaises(ValidationError), med.etapa(Operacion.objects.get(version=otra.version), 'auditor'):
            self.fail()
        with self.assertRaises(ValidationError):
            self.leer(self.run, empresa_id=otra.empresa_id)
        with med.etapa(self.op, 'auditor') as u:
            u.input_tokens = -1
        self.assertTrue(med.detalles[0].parcial)
        self.run.estado = 'completada'
        self.run.save()
        with self.assertRaises(ValidationError):
            med.registrar()
        self.assertFalse(self.run.costos_intentos.exists())
        self.assertFalse(self.p.mediciones.exists())

    def test_lectura_rechaza_producto_ajeno(self):
        med = self.medir(self.run)
        with med.etapa(self.op, 'redactor'):
            pass
        med.registrar()
        empresa_id = self.p.empresa_id
        self.assertEqual(len(self.leer(self.run, empresa_id=empresa_id)), 1)
        otra = Empresa.objects.create(nombre='Otra empresa sintética')
        producto = self.p.version.producto
        type(producto).objects.filter(pk=producto.pk).update(empresa=otra)
        self.assertEqual(self.leer(self.run, empresa_id=empresa_id), ())

    def test_sombra_sin_marca(self):
        run = m.EjecucionAnalisis.objects.create(empresa=self.p.empresa, version=self.p.version,
            modelo_investigacion='simulado', estado='ejecutando', intentos=1)
        with self.assertRaises(ValidationError):
            self.medir(run)
        med = self.medir(run, sombra=True)
        with med.etapa(self.op, 'redactor'):
            pass
        self.assertEqual(med.detalles[0].tokens_totales, 0)
        with self.assertRaises(ValidationError):
            med.registrar()
        self.assertFalse(run.costos_intentos.exists())
        self.assertFalse(m.Piloto.objects.filter(ejecucion=run).exists())
