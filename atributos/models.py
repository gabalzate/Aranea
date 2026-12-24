"""Tenant-scoped candidate attributes, declarations and open hypotheses."""

from django.db import models

from cuentas.managers import TenantManager
from cuentas.models import Empresa
from informes.models import EjecucionAnalisis
from ontologia.models import NormaAplicable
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


class AtributoCandidato(models.Model):
    """One communicable attribute with its independent evidence path."""

    class ViaEvidencia(models.TextChoices):
        COMPOSICION = "composicion", "Composición"
        CRIBADO = "cribado", "Cribado"
        LABORATORIO = "laboratorio", "Laboratorio"
        NORMATIVA = "normativa", "Normativa"

    class Estado(models.TextChoices):
        CANDIDATO = "candidato", "Candidato"
        EN_REVISION = "en_revision", "En revisión"
        RESPALDADO = "respaldado", "Respaldado"
        DESCARTADO = "descartado", "Descartado"

    empresa = models.ForeignKey(
        Empresa, on_delete=models.CASCADE, related_name="atributos_candidatos"
    )
    version = models.ForeignKey(
        Version, on_delete=models.CASCADE, related_name="atributos_candidatos"
    )
    nombre = models.CharField(max_length=200)
    interes_comercial = models.TextField()
    plausibilidad = models.TextField()
    requisitos = models.TextField()
    soportes_presentes = models.TextField(blank=True)
    soportes_pendientes = models.TextField(blank=True)
    costo_validacion = models.TextField(blank=True)
    via_evidencia = models.CharField(max_length=20, choices=ViaEvidencia.choices)
    estado = models.CharField(
        max_length=20, choices=Estado.choices, default=Estado.CANDIDATO
    )
    ejecucion = models.ForeignKey(
        EjecucionAnalisis,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="atributos_candidatos",
    )

    objects = TenantManager()

    class Meta:
        ordering = ["pk"]
        verbose_name = "atributo candidato"
        verbose_name_plural = "atributos candidatos"

    def __str__(self):
        return self.nombre

    def save(self, *args, **kwargs):
        _check_parent_empresa(self, "version")
        _check_parent_empresa(self, "ejecucion")
        super().save(*args, **kwargs)


class Declaracion(models.Model):
    """One regulated message associated with a candidate and its norm."""

    empresa = models.ForeignKey(
        Empresa, on_delete=models.CASCADE, related_name="declaraciones"
    )
    candidato = models.ForeignKey(
        AtributoCandidato,
        on_delete=models.CASCADE,
        related_name="declaraciones",
    )
    texto = models.TextField()
    categoria = models.CharField(max_length=200)
    via_regulatoria = models.TextField()
    soportes = models.TextField(blank=True)
    pendientes = models.TextField(blank=True)
    norma = models.ForeignKey(
        NormaAplicable,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="declaraciones",
    )

    objects = TenantManager()

    class Meta:
        ordering = ["pk"]
        verbose_name = "declaración"
        verbose_name_plural = "declaraciones"

    def __str__(self):
        return self.texto[:80]

    def save(self, *args, **kwargs):
        _check_parent_empresa(self, "candidato")
        super().save(*args, **kwargs)


class Hipotesis(models.Model):
    """One open product question and the evidence that would close it."""

    class Estado(models.TextChoices):
        ABIERTA = "abierta", "Abierta"
        CERRADA = "cerrada", "Cerrada"

    empresa = models.ForeignKey(
        Empresa, on_delete=models.CASCADE, related_name="hipotesis"
    )
    version = models.ForeignKey(
        Version, on_delete=models.CASCADE, related_name="hipotesis"
    )
    enunciado = models.TextField()
    estado = models.CharField(
        max_length=20, choices=Estado.choices, default=Estado.ABIERTA
    )
    evidencia_cierre = models.TextField(blank=True)

    objects = TenantManager()

    class Meta:
        ordering = ["pk"]
        verbose_name = "hipótesis"
        verbose_name_plural = "hipótesis"

    def __str__(self):
        return self.enunciado[:80]

    def save(self, *args, **kwargs):
        _check_parent_empresa(self, "version")
        super().save(*args, **kwargs)
