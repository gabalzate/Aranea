"""Tenant-scoped investment decisions and their validation requests."""

from django.db import models

from atributos.models import AtributoCandidato
from composicion.models import OpcionMejora
from cribado.models import SolicitudCribado
from cuentas.managers import TenantManager
from cuentas.models import Empresa
from productos.models import Version
from validacion.models import Muestra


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
            "Decision no puede vincularse a registros de otra empresa."
        )


class Decision(models.Model):
    """One owner investment decision for a product version."""

    class Tipo(models.TextChoices):
        CRIBADO = "cribado", "Cribado"
        ENSAYO = "ensayo", "Ensayo"
        NO_INVERTIR = "no_invertir", "No invertir"

    empresa = models.ForeignKey(
        Empresa, on_delete=models.CASCADE, related_name="decisiones"
    )
    version = models.ForeignKey(
        Version, on_delete=models.CASCADE, related_name="decisiones"
    )
    tipo = models.CharField(max_length=20, choices=Tipo.choices)
    fecha = models.DateTimeField(auto_now_add=True)
    regla_rango = models.TextField()
    resultado = models.TextField(blank=True)
    opcion_mejora = models.ForeignKey(
        OpcionMejora,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="decisiones",
    )
    atributo_candidato = models.ForeignKey(
        AtributoCandidato,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="decisiones",
    )
    solicitud_cribado = models.ForeignKey(
        SolicitudCribado,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="decisiones",
    )
    muestra = models.ForeignKey(
        Muestra,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="decisiones",
    )

    objects = TenantManager()

    class Meta:
        ordering = ["-fecha", "-pk"]
        verbose_name = "decisión"
        verbose_name_plural = "decisiones"

    def __str__(self):
        return f"Decisión {self.pk}: {self.get_tipo_display()}"

    def save(self, *args, **kwargs):
        for parent_field_name in (
            "version",
            "opcion_mejora",
            "atributo_candidato",
            "solicitud_cribado",
            "muestra",
        ):
            _check_parent_empresa(self, parent_field_name)
        super().save(*args, **kwargs)
