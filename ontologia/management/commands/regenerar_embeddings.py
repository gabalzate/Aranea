"""Regenerate model-specific embeddings for the active ontology catalog."""

from django.core.management.base import BaseCommand
from django.db import transaction

from investigacion import EmbeddingsClient
from investigacion.config import get_settings

from ontologia.models import Concepto, EmbeddingVector, Sinonimo


class Command(BaseCommand):
    help = "Regenera los vectores de conceptos activos y sus sinónimos."

    def __init__(self, *args, embeddings_client=None, **kwargs):
        self.embeddings_client = embeddings_client
        super().__init__(*args, **kwargs)

    def handle(self, *args, **options):
        settings = get_settings()
        embeddings_client = self.embeddings_client or EmbeddingsClient(
            settings=settings
        )
        conceptos = list(
            Concepto.objects.filter(estado=Concepto.Estado.ACTIVO).order_by("pk")
        )
        sinonimos = list(Sinonimo.objects.select_related("concepto").order_by("pk"))
        targets = [
            (
                {"concepto": concepto},
                "\n".join(
                    part
                    for part in (concepto.nombre, concepto.nombre_canonico_en)
                    if part
                ),
            )
            for concepto in conceptos
        ] + [
            ({"sinonimo": sinonimo}, sinonimo.termino) for sinonimo in sinonimos
        ]
        vectors = embeddings_client.embed([text for _, text in targets])

        with transaction.atomic():
            # Vectors from different models are incomparable; regeneration is a
            # complete replacement and also removes stale or inactive owners.
            EmbeddingVector.objects.all().delete()
            EmbeddingVector.objects.bulk_create(
                [
                    EmbeddingVector(
                        **owner,
                        modelo=settings.nan_embedding_model,
                        embedding=embedding,
                    )
                    for (owner, _), embedding in zip(targets, vectors, strict=True)
                ]
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"Regeneración completada: {len(vectors)} vectores "
                f"({len(conceptos)} conceptos, {len(sinonimos)} sinónimos) "
                f"para el modelo {settings.nan_embedding_model}."
            )
        )
