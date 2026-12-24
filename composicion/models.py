"""Tenant-scoped estimates of a finished product's composition."""

from django.db import models

from cuentas.managers import TenantManager
from cuentas.models import Empresa
from informes.models import Aseveracion, EjecucionAnalisis
from ontologia.models import Compuesto
from productos.models import Version


def _check_parent_empresa(record, parent_field_name):
    """Reject a parent link that crosses companies."""
    parent = getattr(record, parent_field_name)
    if (
        record.empresa_id is not None
        and parent is not None
        and parent.empresa_id != record.empresa_id
    ):
        raise ValueError(
            f"El campo {parent_field_name} pertenece a otra empresa; "
            f"{record.__class__.__name__} no puede vincularse a registros "
            "de otra empresa."
        )


class ResultadoComposicion(models.Model):
    """One estimated compound amount produced by a composition run."""

    class Procedencia(models.TextChoices):
        CALCULADA = "calculada", "Calculada"
        ESTIMADA = "estimada", "Estimada"

    empresa = models.ForeignKey(
        Empresa, on_delete=models.CASCADE, related_name="resultados_composicion"
    )
    ejecucion = models.ForeignKey(
        EjecucionAnalisis,
        on_delete=models.CASCADE,
        related_name="resultados_composicion",
    )
    version = models.ForeignKey(
        Version, on_delete=models.CASCADE, related_name="resultados_composicion"
    )
    compuesto = models.ForeignKey(
        Compuesto,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="resultados_composicion",
    )
    compuesto_nombre = models.TextField(blank=True)
    cantidad_estimada = models.DecimalField(
        max_digits=14, decimal_places=6, null=True, blank=True
    )
    unidad = models.TextField(blank=True)
    procedencia = models.CharField(max_length=20, choices=Procedencia.choices)
    certeza = models.CharField(max_length=20, choices=Aseveracion.Certeza.choices)
    supuestos = models.TextField(blank=True)

    objects = TenantManager()

    class Meta:
        verbose_name = "resultado de composición"
        verbose_name_plural = "resultados de composición"

    def __str__(self):
        nombre = self.compuesto.nombre if self.compuesto else self.compuesto_nombre
        return f"{nombre}: {self.cantidad_estimada} {self.unidad}".strip()

    def save(self, *args, **kwargs):
        _check_parent_empresa(self, "ejecucion")
        _check_parent_empresa(self, "version")
        super().save(*args, **kwargs)


class OpcionMejora(models.Model):
    """One proposed process or formulation change for a product version."""

    class Estado(models.TextChoices):
        PROPUESTA = "propuesta", "Propuesta"
        EN_REVISION = "en_revision", "En revisión"
        ACEPTADA = "aceptada", "Aceptada"
        DESCARTADA = "descartada", "Descartada"

    empresa = models.ForeignKey(
        Empresa, on_delete=models.CASCADE, related_name="opciones_mejora"
    )
    version = models.ForeignKey(
        Version, on_delete=models.CASCADE, related_name="opciones_mejora"
    )
    descripcion = models.TextField()
    beneficio_esperado = models.TextField()
    riesgo = models.TextField()
    como_comprobaria = models.TextField()
    relevancia = models.DecimalField(max_digits=5, decimal_places=2)
    estado = models.CharField(
        max_length=20, choices=Estado.choices, default=Estado.PROPUESTA
    )
    ejecucion = models.ForeignKey(
        EjecucionAnalisis,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="opciones_mejora",
    )

    objects = TenantManager()

    class Meta:
        ordering = ["-relevancia", "pk"]
        verbose_name = "opción de mejora"
        verbose_name_plural = "opciones de mejora"

    def __str__(self):
        return self.descripcion[:80]

    def save(self, *args, **kwargs):
        _check_parent_empresa(self, "version")
        _check_parent_empresa(self, "ejecucion")
        super().save(*args, **kwargs)
