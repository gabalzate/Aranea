from dataclasses import replace
from datetime import date

from django.core.exceptions import ValidationError
from django.test import TestCase
from pydantic_ai.usage import RunUsage

from cuentas.models import Empresa
from productos.models import Operacion, Producto, Version

from . import models as m
from .auditor import Atomo, Auditoria, Hallazgo
from .investigador import Fuente
from .privacidad import PilotBlocked, PilotScope
from .registro_piloto import registrar_operacion


def crear_piloto(empresa=None):
    """Diagnóstico sintético en curso y auditoría con propuesta y objeción."""
    empresa = empresa or Empresa.objects.create(nombre='Empresa sintética')
    producto = Producto.objects.create(empresa=empresa, nombre='Producto sintético', categoria='alimento')
    version = Version.objects.create(empresa=empresa, producto=producto, numero=1, fecha=date.today())
    op = Operacion.objects.create(empresa=empresa, version=version, tipo='Mezclado', orden=1)
    version.estado = Version.Estado.CONGELADA
    version.save()
    run = m.EjecucionAnalisis.objects.create(empresa=empresa, version=version, estado='ejecutando',
                                           modelo_investigacion='simulado')
    piloto = m.Piloto.objects.create(empresa=empresa, version=version, ejecucion=run)
    scope = PilotScope(empresa_id=empresa.pk, version_id=version.pk, ejecucion_id=run.pk, operacion_id=op.pk)
    fuente = Fuente('doi:10.1000/prueba', 'texto_completo', 'v1', '§1', 'Dispersión observada.')
    directo = Hallazgo(fuente, 'directo', 'coincide', 'Se midió.', 'harina', 'mezcla',
                       'dispersión', 'solo en laboratorio')
    extra = replace(directo, fuente=replace(fuente, ubicacion='§2', pasaje='Ensayo breve.'),
                    respaldo='insuficiente', limites='sin seguimiento')
    meta = Hallazgo(Fuente('pmid:123', 'metadatos', 'v2', '', ''),
                    'inaccesible', 'incierta', 'Solo metadatos.')
    texto = 'Se observó dispersión.'
    otro = 'La mezcla es estable.'
    return piloto, Auditoria(scope, (
        Atomo(0, texto, texto, True, (directo, extra, meta)),
        Atomo(1, otro, otro, True, (extra, meta)),
    ), RunUsage())


class RegistroTests(TestCase):
    def setUp(self):
        self.p, self.a = crear_piloto()

    def registrar(self, auditoria=None):
        return registrar_operacion(auditoria or self.a, empresa_id=self.p.empresa_id)

    def test_captura_y_reintento(self):
        registro = self.registrar()
        self.assertEqual(self.registrar(), registro)
        registro.refresh_from_db()
        ficha, otra = registro.atomos
        claim, segunda = self.p.ejecucion.aseveraciones.order_by('pk')
        self.assertEqual([ficha['aseveracion_id'], otra['aseveracion_id']], [claim.pk, segunda.pk])
        self.assertEqual(claim.certeza, 'hipotesis')
        self.assertEqual(claim.dependencias.get().elemento_id, self.a.scope.operacion_id)
        self.assertEqual(list(claim.fuentes.order_by('pk').values_list('acceso', flat=True)),
                         ['texto_completo', 'metadatos'])
        self.assertEqual(ficha['hallazgos'][1]['fuente']['pasaje'], 'Ensayo breve.')
        self.assertEqual(ficha['hallazgos'][1]['limites'], 'sin seguimiento')
        self.assertIn('Hipótesis: Se observó dispersión.', ficha['propuesta'])
        self.assertIsNone(otra['propuesta'])
        for obj in (registro, self.p):
            with self.assertRaises(ValidationError):
                obj.save()
            with self.assertRaises(ValidationError):
                obj.delete()

    def test_vacio_cierra_y_rechaza_conflicto(self):
        vacia = replace(self.a, atomos=())
        self.assertEqual(self.registrar(vacia).atomos, [])
        with self.assertRaises(PilotBlocked):
            self.registrar()
        self.assertFalse(m.Aseveracion.objects.exists())

    def test_rollback_segundo_atomo(self):
        primero, segundo = self.a.atomos
        with self.assertRaises(PilotBlocked):
            self.registrar(replace(self.a, atomos=(primero, replace(segundo, hallazgos=()))))
        for model in (m.OperacionPiloto, m.Aseveracion, m.FuenteAseveracion, m.DependenciaAseveracion):
            self.assertFalse(model.objects.exists())

    def test_aislamiento_y_etapa_incluso_sin_atomos(self):
        otra, b = crear_piloto(Empresa.objects.create(nombre='Otra empresa'))
        for campo in vars(b.scope):
            with self.subTest(campo=campo), self.assertRaises(PilotBlocked):
                self.registrar(replace(self.a, scope=replace(self.a.scope, **{campo: getattr(b.scope, campo)})))
        vacia = replace(self.a, atomos=())
        legacy = m.EjecucionAnalisis.objects.create(empresa=self.p.empresa, version=self.p.version,
                                                    estado='ejecutando', modelo_investigacion='simulado')
        with self.assertRaises(PilotBlocked):
            self.registrar(replace(vacia, scope=replace(vacia.scope, ejecucion_id=legacy.pk)))
        self.p.ejecucion.transition_to('completada')
        with self.assertRaises(PilotBlocked):
            self.registrar(vacia)
        self.assertFalse(m.OperacionPiloto.objects.exists())
        self.assertFalse(m.Aseveracion.objects.exists())
