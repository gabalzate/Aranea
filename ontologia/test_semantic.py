"""Behavior tests for pgvector semantic search (spec S5 and section 6.1)."""

from io import StringIO

from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase

from .governance import registrar_propuesta
from .management.commands.regenerar_embeddings import (
    Command as RegenerarEmbeddingsCommand,
)
from .models import (
    EMBEDDING_VECTOR_DIMENSION,
    Concepto,
    EmbeddingVector,
    Propuesta,
    Sinonimo,
    VersionOntologia,
)
from .services import buscar_por_significado, concepto_equivalente


def vector(x=0.0, y=0.0):
    values = [0.0] * EMBEDDING_VECTOR_DIMENSION
    values[0] = x
    values[1] = y
    return values


class FakeEmbeddingsClient:
    def __init__(self, mapping=None):
        self.mapping = mapping or {}
        self.calls = []

    def embed(self, texts):
        self.calls.append(list(texts))
        if self.mapping:
            return [self.mapping[text] for text in texts]
        return [vector(float(index + 1), 1.0) for index in range(len(texts))]


class RegenerarEmbeddingsTests(TestCase):
    def setUp(self):
        self.version = VersionOntologia.objects.create(
            numero=1,
            estado=VersionOntologia.Estado.ACTIVA,
            cambios="Vigente",
        )
        self.concepto = Concepto.objects.create(
            nombre="Horneado",
            nombre_canonico_en="Baking",
            tipo="operacion",
            estado=Concepto.Estado.ACTIVO,
            version=self.version,
        )
        self.sinonimo = Sinonimo.objects.create(
            concepto=self.concepto, termino="Hornear"
        )

    def test_regeneration_stores_active_concepts_and_synonyms_and_replaces_model(self):
        EmbeddingVector.objects.create(
            concepto=self.concepto,
            modelo="old-model",
            embedding=vector(1.0),
        )
        Concepto.objects.create(
            nombre="Borrador",
            tipo="operacion",
            estado=Concepto.Estado.CANDIDATO,
            version=self.version,
        )
        client = FakeEmbeddingsClient()
        output = StringIO()

        call_command(
            RegenerarEmbeddingsCommand(embeddings_client=client), stdout=output
        )
        call_command(
            RegenerarEmbeddingsCommand(
                embeddings_client=FakeEmbeddingsClient()
            ),
            stdout=StringIO(),
        )

        rows = EmbeddingVector.objects.select_related("concepto", "sinonimo")
        self.assertEqual(rows.count(), 2)
        self.assertEqual(
            {row.modelo for row in rows}, {"qwen3-embedding"}
        )
        self.assertTrue(rows.filter(concepto=self.concepto).exists())
        self.assertTrue(rows.filter(sinonimo=self.sinonimo).exists())
        self.assertFalse(rows.filter(modelo="old-model").exists())
        self.assertEqual(client.calls, [["Horneado\nBaking", "Hornear"]])
        self.assertIn("2 vectores", output.getvalue())
        self.assertIn("qwen3-embedding", output.getvalue())

    def test_embedding_has_exactly_one_owner_and_is_unique_per_model(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            EmbeddingVector.objects.create(modelo="qwen3-embedding", embedding=vector())
        with self.assertRaises(IntegrityError), transaction.atomic():
            EmbeddingVector.objects.create(
                concepto=self.concepto,
                sinonimo=self.sinonimo,
                modelo="qwen3-embedding",
                embedding=vector(),
            )

        EmbeddingVector.objects.create(
            concepto=self.concepto,
            modelo="qwen3-embedding",
            embedding=vector(),
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            EmbeddingVector.objects.create(
                concepto=self.concepto,
                modelo="qwen3-embedding",
                embedding=vector(1.0),
            )


class SemanticSearchTests(TestCase):
    def setUp(self):
        version = VersionOntologia.objects.create(
            numero=1,
            estado=VersionOntologia.Estado.ACTIVA,
            cambios="Vigente",
        )
        self.horneado = Concepto.objects.create(
            nombre="Horneado en seco",
            tipo="operacion",
            estado=Concepto.Estado.ACTIVO,
            version=version,
        )
        self.fermentacion = Concepto.objects.create(
            nombre="Fermentación",
            tipo="operacion",
            estado=Concepto.Estado.ACTIVO,
            version=version,
        )
        self.hornear = Sinonimo.objects.create(
            concepto=self.horneado, termino="Hornear"
        )

    def test_search_returns_nearest_concept_by_cosine_distance(self):
        EmbeddingVector.objects.create(
            sinonimo=self.hornear,
            modelo="qwen3-embedding",
            embedding=vector(1.0, 0.0),
        )
        EmbeddingVector.objects.create(
            concepto=self.fermentacion,
            modelo="qwen3-embedding",
            embedding=vector(0.0, 1.0),
        )
        client = FakeEmbeddingsClient({"tostado": vector(1.0, 0.0)})

        results = buscar_por_significado(
            "tostado", k=2, embeddings_client=client
        )

        self.assertEqual(
            [result.concepto for result in results],
            [self.horneado, self.fermentacion],
        )
        self.assertAlmostEqual(results[0].distancia, 0.0)
        self.assertAlmostEqual(results[0].score, 1.0)
        self.assertAlmostEqual(results[1].distancia, 1.0)

    def test_equivalent_returns_concept_within_cosine_threshold(self):
        EmbeddingVector.objects.create(
            concepto=self.horneado,
            modelo="qwen3-embedding",
            embedding=vector(1.0, 0.1),
        )
        client = FakeEmbeddingsClient({"tostado": vector(1.0, 0.0)})

        equivalent = concepto_equivalente(
            "tostado", 0.01, embeddings_client=client
        )

        self.assertEqual(equivalent, self.horneado)

    def test_equivalent_returns_none_outside_cosine_threshold(self):
        EmbeddingVector.objects.create(
            concepto=self.horneado,
            modelo="qwen3-embedding",
            embedding=vector(1.0, 0.1),
        )
        client = FakeEmbeddingsClient({"tostado": vector(1.0, 0.0)})

        equivalent = concepto_equivalente(
            "tostado", 0.001, embeddings_client=client
        )

        self.assertIsNone(equivalent)


class ProposalSemanticTests(TestCase):
    def setUp(self):
        self.version = VersionOntologia.objects.create(
            numero=1,
            estado=VersionOntologia.Estado.ACTIVA,
            cambios="Vigente",
        )
        self.concepto = Concepto.objects.create(
            nombre="Horneado",
            tipo="operacion",
            estado=Concepto.Estado.ACTIVO,
            version=self.version,
        )

    def test_equivalent_records_draft_synonym_instead_of_new_proposal(self):
        result = registrar_propuesta(
            termino="Tostado",
            definicion_sugerida="Calentamiento seco.",
            evidencia="Evidencia del producto.",
            conceptos_cercanos="Horneado",
            buscador_equivalente=lambda termino, umbral: self.concepto,
        )

        self.assertIsInstance(result, Sinonimo)
        self.assertEqual(result.termino, "Tostado")
        self.assertEqual(result.concepto.nombre, self.concepto.nombre)
        self.assertEqual(result.concepto.estado, Concepto.Estado.CANDIDATO)
        self.assertFalse(Propuesta.objects.exists())
        self.assertFalse(self.concepto.sinonimos.exists())

    def test_without_equivalent_preserves_normal_proposal_registration(self):
        result = registrar_propuesta(
            termino="Tostado",
            definicion_sugerida="Calentamiento seco.",
            evidencia="Evidencia del producto.",
            conceptos_cercanos="Horneado",
            buscador_equivalente=lambda termino, umbral: None,
        )

        self.assertIsInstance(result, Propuesta)
        self.assertEqual(result.termino, "Tostado")
        self.assertFalse(Sinonimo.objects.exists())
