from datetime import date
from unittest.mock import Mock

from django.test import TestCase

from cuentas.models import Empresa
from investigacion.models import AcademicResult
from investigacion.research import ResearchClients, _search_or_empty
from productos.models import Ingrediente, Operacion, Parametro, Producto, Version

from .models import EjecucionAnalisis, PilotSearch
from .privacidad import PilotBlocked, PilotScope


class PrivacyTests(TestCase):
    def setUp(self):
        self.company = Empresa.objects.create(nombre="Privada")
        product = Producto.objects.create(
            empresa=self.company, nombre="Marca", objetivo="Expandir mercado reservado"
        )
        self.version = Version.objects.create(
            producto=product, empresa=self.company, numero=1,
            estado=Version.Estado.CONGELADA, fecha=date.today(),
        )
        Ingrediente.objects.create(
            empresa=self.company, version=self.version, nombre="Secreto",
            proveedor="Proveedor", cantidad=42, unidad="kg",
        )
        self.op = Operacion.objects.create(
            version=self.version, empresa=self.company, tipo="Fritura",
            descripcion="Lote único precio 900", orden=1,
        )
        self.run1 = self.new_run()
        self.scope = self.boundary()
        self.result = AcademicResult(
            title="Public paper", source="Index", source_url="https://example.org",
            retrieval_date=date.today(),
        )
        self.provider = Mock()
        self.provider.search.return_value = [self.result]
        self.clients = ResearchClients(*([self.provider] * 4))

    def new_run(self):
        return EjecucionAnalisis.objects.create(
            empresa=self.company, version=self.version,
            estado=EjecucionAnalisis.Estado.EJECUTANDO,
        )

    def boundary(self, **changes):
        ids = dict(empresa_id=self.company.pk, version_id=self.version.pk,
                   ejecucion_id=self.run1.pk, operacion_id=self.op.pk)
        return PilotScope(**(ids | changes))

    def test_only_public_topics_even_on_tools_and_retries(self):
        question, derived = self.scope.topics()
        self.assertEqual((question, derived), ("acrylamide formation", "lipid uptake"))
        clients = self.scope.guard(self.clients)
        for client in vars(clients).values():
            for leak in ("42 kg", "Secreto", "Proveedor", self.op.descripcion,
                         "Marca", "Privada", "unknown", "../", "\n"):
                with self.assertRaises(PilotBlocked):
                    client.search(question + leak)
            self.provider.search.assert_not_called()
        self.assertEqual(clients.pubmed.search(derived), [self.result])
        self.provider.search.assert_called_once_with(derived, 5)

    def test_catalog_operations_only_send_public_topics(self):
        Parametro.objects.create(empresa=self.company, operacion=self.op,
                                 nombre="Temperatura secreta", valor="173", unidad="C")
        client = self.scope.guard(self.clients).pubmed
        cases = {
            "Horneado": ("thermal degradation", "acrylamide formation"),
            "Mezclado/recubrimiento": ("food dispersion stability", "emulsion stability"),
            "Secado a baja temperatura": ("moisture diffusion", "water activity"),
            "Fermentacion": ("food acidification", "microbial metabolism"),
        }
        for kind, topics in cases.items():
            with self.subTest(kind=kind):
                Operacion.objects.filter(pk=self.op.pk).update(tipo=kind)
                self.assertEqual(self.scope.topics(), topics)
                self.provider.search.reset_mock()
                for query in (kind, topics[0] + " 173 C", topics[1] + " Secreto"):
                    with self.assertRaises(PilotBlocked):
                        client.search(query)
                self.provider.search.assert_not_called()
                for topic in topics:
                    self.result.abstract = "173 C"
                    with self.assertRaises(PilotBlocked):
                        client.search(topic)
                    self.provider.search.assert_called_once_with(topic, 5)
                    self.assertFalse(PilotSearch.objects.filter(topic=topic).exists())
                    self.provider.search.reset_mock()
                    self.result.abstract = "Public observation"
                    self.assertEqual(client.search(topic), [self.result])
                    self.provider.search.assert_called_once_with(topic, 5)
                    self.provider.search.reset_mock()

    def test_catalog_near_matches_are_not_operations(self):
        client = self.scope.guard(self.clients).pubmed
        for kind, topic in (
            ("Horneado 173 C", "thermal degradation"),
            ("Mezclado / recubrimiento", "food dispersion stability"),
            ("Secado", "moisture diffusion"),
            ("Fermentacion\nSecreto", "food acidification"),
        ):
            with self.subTest(kind=kind):
                Operacion.objects.filter(pk=self.op.pk).update(tipo=kind)
                with self.assertRaises(PilotBlocked):
                    client.search(topic)
        self.provider.search.assert_not_called()
        self.assertFalse(PilotSearch.objects.exists())

    def test_no_fallback_or_identifier_collision(self):
        for kind in ("", "Fritura 42 kg", "No clasificada"):
            Operacion.objects.filter(pk=self.op.pk).update(tipo=kind)
            with self.assertRaises(PilotBlocked):
                self.scope.topics()
        self.op.save()
        Ingrediente.objects.update(proveedor="acrylamide")
        with self.assertRaises(PilotBlocked):
            self.scope.topics()

    def test_error_is_generic_and_failure_not_reused(self):
        client = self.scope.guard(self.clients).crossref
        query = self.scope.topics()[0]
        self.provider.search.side_effect = RuntimeError(self.op.descripcion)
        with self.assertNoLogs(level="WARNING"), self.assertRaises(PilotBlocked) as raised:
            client.search(query)
        self.assertEqual(str(raised.exception), "Investigación no disponible.")
        self.assertIsNone(raised.exception.__context__)
        self.provider.search.side_effect = None
        self.assertEqual(client.search(query), [self.result])
        self.assertEqual(self.provider.search.call_count, 2)

    def test_checkpoint_is_scoped_and_revalidated(self):
        query = self.scope.topics()[0]
        client = self.scope.guard(self.clients).openalex
        client.search(query)
        self.assertEqual(self.boundary().guard(self.clients).openalex.search(query), [self.result])
        self.provider.search.assert_called_once_with(query, 5)
        other = Operacion.objects.create(
            empresa=self.company, version=self.version, tipo="Fritura", orden=2,
        )
        for scope in (self.boundary(operacion_id=other.pk),
                      self.boundary(ejecucion_id=self.new_run().pk)):
            scope.guard(self.clients).openalex.search(query)
        self.assertEqual(self.provider.search.call_count, 3)
        for field in ("empresa_id", "version_id", "operacion_id", "ejecucion_id"):
            with self.assertRaises(PilotBlocked):
                self.boundary(**{field: 999999}).guard(self.clients).openalex.search(query)
        EjecucionAnalisis.objects.update(estado=EjecucionAnalisis.Estado.FALLIDA)
        with self.assertRaises(PilotBlocked):
            client.search(query)
        self.assertEqual(self.provider.search.call_count, 3)

    def test_tool_logs_and_checkpoints_exclude_sensitive_echoes(self):
        client = self.scope.guard(self.clients).pubmed
        query = self.scope.topics()[0]
        for leak in ("42 kg", "Proveedor", "Secreto", self.op.descripcion,
                     self.version.producto.objetivo):
            with self.subTest(leak=leak):
                self.result.abstract = leak
                with self.assertLogs("investigacion.research", level="WARNING") as logs:
                    results = _search_or_empty(client, source="PubMed", query=query, limit=5)
                self.assertEqual(results, [])
                self.assertNotIn(leak, str(logs.output))
                self.assertFalse(PilotSearch.objects.exists())

    def test_sensitive_context_does_not_reach_checkpoints_or_follow_up_calls(self):
        self.company.categoria = "Segmento reservado"
        self.company.save()
        self.version.cambios = "Prototipo exclusivo"
        self.version.save()
        Parametro.objects.create(empresa=self.company, operacion=self.op,
                                 nombre="Temperatura secreta", valor="173", unidad="C")
        client = self.scope.guard(self.clients).pubmed
        topic = self.scope.topics()[0]
        echoes = ("precio 900", self.company.categoria, self.version.cambios,
                  "Temperatura secreta 173 C", "173 C")
        for limit, phrase in enumerate(echoes, 1):
            with self.subTest(phrase=phrase):
                self.result.abstract = phrase
                with self.assertRaises(PilotBlocked):
                    client.search(topic, limit=limit)
                self.assertFalse(PilotSearch.objects.exists())
        self.result.abstract = "Scientific observation"
        self.assertEqual(client.search(topic), [self.result])

    def test_public_connectors_and_isolated_digits_are_not_identifiers(self):
        self.op.descripcion = "Freír en aceite de la casa"
        self.op.save()
        Parametro.objects.create(empresa=self.company, operacion=self.op,
                                 nombre="Índice interno", valor="5", unidad="")
        client = self.scope.guard(self.clients).pubmed
        topic = self.scope.topics()[0]
        for limit, title in enumerate(("Efecto de la fritura", "Food Chemistry vol 5"), 1):
            with self.subTest(title=title):
                self.result.title = title
                self.assertEqual(client.search(topic, limit), [self.result])

    def test_cross_company_and_stale_version(self):
        other = Empresa.objects.create(nombre="Ajena")
        client = self.scope.guard(self.clients).pubmed
        query = self.scope.topics()[0]
        Operacion.objects.update(empresa=other)
        with self.assertRaises(PilotBlocked):
            client.search(query)
        self.op.save()
        Version.objects.update(estado=Version.Estado.BORRADOR)
        with self.assertRaises(PilotBlocked):
            client.search(query)
        self.provider.search.assert_not_called()
