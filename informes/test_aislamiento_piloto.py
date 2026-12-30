from datetime import date
from io import StringIO
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.core.management import call_command, CommandError
from django.test import TestCase
from django.urls import reverse

from evidencia.models import FichaEvidencia
from evidencia.services import render_ficha_html
from ontologia.management.commands.enriquecer_ontologia import Command, LEMON_DOI
from ontologia.models import Compuesto
from ontologia.test_enriquecer import FakeEmbeddingsClient
from productos.models import Version

from .models import Aseveracion, EjecucionAnalisis, RevisionInforme, ReutilizacionConclusion
from .registro_piloto import registrar_operacion
from .reutilizacion import evaluar_reutilizacion
from .test_registro_piloto import crear_piloto


class AislamientoPilotoTests(TestCase):
    def setUp(self):
        piloto, auditoria = crear_piloto()
        self.empresa = piloto.empresa
        self.version = piloto.version
        self.producto = self.version.producto
        self.user = get_user_model().objects.create_superuser(
            username='revisor', empresa=self.empresa, password=None,
        )
        registrar_operacion(auditoria, empresa_id=self.empresa.pk)
        self.claim = piloto.ejecucion.aseveraciones.first()
        self.revision = RevisionInforme.objects.create(
            ejecucion=piloto.ejecucion, empresa=self.empresa,
        )
        # Simular datos residuales sin depender del servicio de publicación:
        # incluso con estado publicado, el consumidor no debe leer filas vivas.
        RevisionInforme.objects.filter(pk=self.revision.pk).update(estado=RevisionInforme.Estado.PUBLICADA)
        self.revision.refresh_from_db()
        self.nueva = Version.objects.create(
            producto=self.producto, empresa=self.empresa, numero=2,
            fecha=date.today(), version_origen=self.version,
        )
        self.out, self.err = StringIO(), StringIO()

    def test_ficha_sin_afirmaciones(self):
        ficha = FichaEvidencia.objects.create(empresa=self.empresa, revision=self.revision)
        html = render_ficha_html(ficha)
        self.assertNotIn(self.claim.texto, html)
        self.assertIn('No hay afirmaciones vigentes para mostrar en esta ficha.', html)

    def test_no_reutiliza_pero_conserva_dependencias(self):
        self.assertEqual(evaluar_reutilizacion(self.nueva), [])
        self.assertFalse(ReutilizacionConclusion.objects.exists())
        self.assertTrue(self.claim.dependencias.exists())

    def test_comparacion_omite_revision(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('version_compare', args=[self.producto.pk]),
                                   {'a': self.version.pk, 'b': self.nueva.pk})
        self.assertNotContains(response, '2 aseveraciones')
        self.assertEqual(dict(response.context['historial_por_version'])[self.version], [])

    @patch('informes.management.commands.respaldar_aseveraciones.resolver_pasaje', return_value='Texto')
    def test_respaldo_no_consulta_ni_modifica(self, resolver):
        Aseveracion.objects.filter(pk=self.claim.pk).update(fuente_doi=LEMON_DOI)
        self.assertIsNone(call_command('respaldar_aseveraciones', stdout=self.out, stderr=self.err))
        resolver.assert_not_called()
        self.claim.refresh_from_db()
        self.assertEqual(self.claim.fuente_pasaje, '')
        self.assertEqual(self.out.getvalue(), 'Aseveraciones respaldadas: 0. Aseveraciones aún sin pasaje: 0.\n')
        self.assertEqual(self.err.getvalue(), '')

    def historical_claim(self):
        run = EjecucionAnalisis.objects.create(
            empresa=self.empresa, version=self.version, estado=EjecucionAnalisis.Estado.COMPLETADA,
        )
        return Aseveracion.objects.create(
            empresa=self.empresa, ejecucion=run, texto='limoneno y citral',
            procedencia=self.claim.procedencia, certeza=self.claim.certeza,
            fuente_doi=LEMON_DOI, fuente_titulo='Fuente histórica',
            verificacion=Aseveracion.Verificacion.VERIFIED,
        )

    @patch('informes.management.commands.respaldar_aseveraciones.resolver_pasaje', return_value='Texto')
    def test_respalda_historica_de_la_misma_empresa(self, resolver):
        claim = self.historical_claim()
        self.assertIsNone(call_command('respaldar_aseveraciones', empresa=self.empresa.nombre,
                                       stdout=self.out, stderr=self.err))
        claim.refresh_from_db()
        self.assertEqual(claim.fuente_pasaje, 'Texto')
        resolver.assert_called_once_with(doi=LEMON_DOI, pmid=None, title='Fuente histórica')
        self.assertEqual(self.out.getvalue(), 'Aseveraciones respaldadas: 1. Aseveraciones aún sin pasaje: 0.\n')
        self.assertEqual(self.err.getvalue(), '')

    def test_enriquece_con_fuente_historica_del_mismo_producto(self):
        self.historical_claim()
        research = Mock()
        command = Command(research=research, embeddings_client=FakeEmbeddingsClient(),
                          settings=SimpleNamespace(nan_embedding_model='fake'), verifier=Mock())
        self.assertIsNone(call_command(command, empresa=self.empresa.nombre, producto=self.producto.pk,
                                       stdout=self.out, stderr=self.err))
        research.assert_not_called()
        self.assertIn('Fuente histórica', self.out.getvalue())
        self.assertEqual(self.err.getvalue(), '')
        self.assertEqual(Compuesto.objects.count(), 2)

    def test_no_promueve_cita_piloto(self):
        Aseveracion.objects.filter(pk=self.claim.pk).update(
            texto='limoneno y citral', fuente_doi=LEMON_DOI,
            verificacion=Aseveracion.Verificacion.VERIFIED,
        )
        self.assert_enrichment_blocked()

    def test_sin_cita_no_inicia_investigacion(self):
        self.assert_enrichment_blocked()

    def assert_enrichment_blocked(self):
        research = Mock(return_value=SimpleNamespace(claims=[]))
        embeddings = Mock(wraps=FakeEmbeddingsClient())
        command = Command(research=research, embeddings_client=embeddings,
                          settings=SimpleNamespace(nan_embedding_model='fake'), verifier=Mock())
        with self.assertRaisesMessage(CommandError, 'El piloto no admite enriquecimiento sin una cita histórica verificada.'):
            call_command(command, empresa=str(self.empresa.pk), producto=self.producto.pk,
                         stdout=self.out, stderr=self.err)
        research.assert_not_called()
        embeddings.embed.assert_not_called()
        self.assertFalse(Compuesto.objects.exists())
        self.assertEqual((self.out.getvalue(), self.err.getvalue()), ('', ''))
