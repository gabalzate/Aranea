"""Explicit, idempotent working estimates for the peanut demonstration case."""

from decimal import Decimal

from django.db import transaction

from ontologia.models import Compuesto

from .models import ContenidoCompuesto

_ESTIMATES = {
    "Limoneno": (
        Decimal("0.0075"),
        "ESTIMACIÓN ARANEA, NO MEDIDA: fracción de limoneno en jugo de limón "
        "fijada en 0,0075 (0,75 % en masa), punto medio del intervalo "
        "orientativo 0,5–1,0 %; pendiente de validación bibliográfica y "
        "analítica. No representa una medición del ingrediente del cliente.",
    ),
    "Citral": (
        Decimal("0.0010"),
        "ESTIMACIÓN ARANEA, NO MEDIDA: fracción de citral en jugo de limón "
        "fijada en 0,0010 (0,10 % en masa), supuesto provisional de trabajo; "
        "pendiente de validación bibliográfica y analítica. No representa una "
        "medición del ingrediente del cliente.",
    ),
}


def seed_peanut_lemon_estimates(ingrediente):
    """Declare the lemon-juice estimates without presenting them as measured."""
    contenidos = []
    with transaction.atomic():
        for nombre, (fraccion, supuestos) in _ESTIMATES.items():
            compuesto = (
                Compuesto.objects.filter(nombre__iexact=nombre).order_by("pk").first()
            )
            if compuesto is None:
                raise ValueError(
                    f"El compuesto {nombre!r} debe existir en el acervo antes "
                    "de declarar el contenido estimado del jugo de limón."
                )
            contenido, _created = ContenidoCompuesto.objects.update_or_create(
                ingrediente=ingrediente,
                compuesto=compuesto,
                defaults={
                    "empresa": ingrediente.empresa,
                    "fraccion": fraccion,
                    "procedencia": ContenidoCompuesto.Procedencia.ESTIMADA,
                    "supuestos": supuestos,
                },
            )
            contenidos.append(contenido)
    return contenidos
