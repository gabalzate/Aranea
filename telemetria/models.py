"""Tenant-scoped posterior-use milestones."""

from django.db import models

from cuentas.managers import TenantManager
from cuentas.models import Empresa


class HitoUso(models.Model):
    """The first occurrence of one posterior-use milestone (S2)."""

    class Tipo(models.TextChoices):
        PRIMERA_VISTA_REVISION = "primera_vista_revision", "Primera vista de revisión"
        PRIMERA_DECISION = "primera_decision", "Primera decisión"
        PRIMERA_DESCARGA_FICHA = "primera_descarga_ficha", "Primera descarga de ficha"

    class Origen(models.TextChoices):
        CLIENTE = "cliente", "Cliente"
        EVALUACION = "evaluacion", "Evaluación"
        DEMO = "demo", "Demostración"

    empresa = models.ForeignKey(
        Empresa,
        on_delete=models.CASCADE,
        related_name="hitos_uso",
    )
    tipo = models.CharField(max_length=32, choices=Tipo.choices)
    referencia_id = models.PositiveBigIntegerField()
    fecha = models.DateTimeField(auto_now_add=True)
    origen = models.CharField(
        max_length=20,
        choices=Origen.choices,
        default=Origen.CLIENTE,
    )

    objects = TenantManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("empresa", "tipo", "referencia_id"),
                name="hito_uso_unico_por_referencia",
            )
        ]
        verbose_name = "hito de uso"
        verbose_name_plural = "hitos de uso"

    def __str__(self):
        return f"{self.get_tipo_display()} #{self.referencia_id}"
