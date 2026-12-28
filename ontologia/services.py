"""Semantic retrieval services backed by exact pgvector cosine distance."""

from dataclasses import dataclass, replace

from django.db.models import FloatField, Q
from django.db.models.expressions import RawSQL

from investigacion import EmbeddingsClient
from investigacion.config import get_settings

from .fields import serialize_vector
from .models import Concepto, EmbeddingVector


@dataclass(frozen=True)
class ResultadoBusqueda:
    """A concept and the cosine distance of its nearest embedded label."""

    concepto: Concepto
    distancia: float

    @property
    def score(self) -> float:
        """Return cosine similarity, the complementary score to distance."""

        return 1.0 - self.distancia


def _client_and_model(modelo, embeddings_client):
    settings = get_settings()
    modelo = modelo or settings.nan_embedding_model
    if embeddings_client is None:
        if modelo != settings.nan_embedding_model:
            settings = replace(settings, nan_embedding_model=modelo)
        embeddings_client = EmbeddingsClient(settings=settings)
    return embeddings_client, modelo


def buscar_por_significado(
    query, k=5, modelo=None, *, embeddings_client=None
):
    """Return active concepts ordered by their nearest label's cosine distance.

    The catalog is small, so this deliberately performs an exact scan without a
    vector index. HNSW supports at most 2,000 dimensions; indexing the current
    4,096-dimensional vectors would first require dimensionality reduction.
    """

    if not query.strip():
        raise ValueError("query must not be empty")
    if k < 1:
        raise ValueError("k must be at least 1")
    embeddings_client, modelo = _client_and_model(modelo, embeddings_client)
    query_vector = embeddings_client.embed([query])[0]

    rows = (
        EmbeddingVector.objects.filter(modelo=modelo)
        .filter(
            Q(concepto__estado=Concepto.Estado.ACTIVO)
            | Q(sinonimo__concepto__estado=Concepto.Estado.ACTIVO)
        )
        .select_related("concepto", "sinonimo__concepto")
        .annotate(
            distancia=RawSQL(
                "embedding <=> %s::vector",
                (serialize_vector(query_vector),),
                output_field=FloatField(),
            )
        )
        .order_by("distancia", "pk")
    )
    results = []
    seen = set()
    for row in rows:
        concepto = row.concepto or row.sinonimo.concepto
        if concepto.pk in seen:
            continue
        seen.add(concepto.pk)
        results.append(
            ResultadoBusqueda(concepto=concepto, distancia=float(row.distancia))
        )
        if len(results) == k:
            break
    return results


def concepto_equivalente(
    termino, umbral, modelo=None, *, embeddings_client=None
):
    """Return the nearest active concept when it is within cosine threshold."""

    results = buscar_por_significado(
        termino,
        k=1,
        modelo=modelo,
        embeddings_client=embeddings_client,
    )
    if results and results[0].distancia <= umbral:
        return results[0].concepto
    return None
