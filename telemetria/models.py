"""Tenant-scoped operational telemetry and posterior-use milestones."""

from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models

from cuentas.managers import TenantManager
from cuentas.models import Empresa
from informes.models import EjecucionAnalisis, RevisionInforme


def _check_parent_empresa(record, parent_field_name):
    """Keep tenant-scoped telemetry attached to a parent in the same company."""
    parent = getattr(record, parent_field_name)
    if (
        record.empresa_id is not None
        and parent is not None
        and parent.empresa_id != record.empresa_id
    ):
        raise ValueError(
            f"The {parent_field_name} belongs to a different empresa; "
            f"{record.__class__.__name__} cannot cross company boundaries."
        )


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


class SeleccionModelo(models.Model):
    """Global selection log; the last saved choice is used for new requests."""

    nombre = models.CharField(max_length=128)
    fecha = models.DateTimeField(auto_now_add=True)


class IntentoCosto(models.Model):
    """Known or estimated COP amounts for one research attempt.

    ``None`` amount components are unknown and pending reconciliation, not free.
    One row represents the whole execution attempt, including all its operations.
    """

    empresa = models.ForeignKey(
        Empresa, on_delete=models.CASCADE, related_name="costos_intentos"
    )
    ejecucion = models.ForeignKey(
        EjecucionAnalisis, on_delete=models.CASCADE, related_name="costos_intentos"
    )
    intento = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    costo_api = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        null=True,
        blank=True,
        default=None,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    costo_compute = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        null=True,
        blank=True,
        default=None,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    moneda = models.CharField(max_length=3, default="COP")
    origen = models.CharField(
        max_length=20,
        choices=HitoUso.Origen.choices,
        default=HitoUso.Origen.CLIENTE,
    )
    estimado = models.BooleanField(default=False)
    tokens_entrada = models.PositiveBigIntegerField(null=True, blank=True)
    tokens_salida = models.PositiveBigIntegerField(null=True, blank=True)
    tokens_totales = models.PositiveBigIntegerField(null=True, blank=True)
    duracion_ms = models.PositiveBigIntegerField(null=True, blank=True)
    parcial = models.BooleanField(null=True, blank=True)

    objects = TenantManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("ejecucion", "intento"),
                name="intento_costo_unico_por_ejecucion",
            ),
            models.CheckConstraint(
                condition=models.Q(intento__gt=0),
                name="intento_costo_numero_positivo",
            ),
        ]
        verbose_name = "costo de intento"
        verbose_name_plural = "costos de intentos"

    def save(self, *args, **kwargs):
        _check_parent_empresa(self, "ejecucion")
        super().save(*args, **kwargs)


class TrabajoRevision(models.Model):
    """One editable entry of active reviewer minutes for a report review."""

    empresa = models.ForeignKey(
        Empresa, on_delete=models.CASCADE, related_name="trabajos_revision"
    )
    revision = models.ForeignKey(
        RevisionInforme, on_delete=models.CASCADE, related_name="trabajos_revision"
    )
    minutos = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    origen = models.CharField(
        max_length=20,
        choices=HitoUso.Origen.choices,
        default=HitoUso.Origen.CLIENTE,
    )

    objects = TenantManager()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(minutos__gt=0),
                name="trabajo_revision_minutos_positivos",
            )
        ]
        verbose_name = "trabajo de revisión"
        verbose_name_plural = "trabajos de revisión"

    def save(self, *args, **kwargs):
        _check_parent_empresa(self, "revision")
        super().save(*args, **kwargs)


class ResolucionElemento(models.Model):
    """The request-time acervo outcome for one distinct diagnosis element.

    The classification is anchored to ``ejecucion.fecha``. Later acervo additions
    do not rewrite a ``nuevo`` outcome; retries update this row rather than adding
    another element.
    """

    class Tipo(models.TextChoices):
        OPERACION = "operacion", "Operación"
        COMPUESTO = "compuesto", "Compuesto"
        REFERENCIA = "referencia", "Referencia"

    class Resultado(models.TextChoices):
        ACERVO = "acervo", "Acervo"
        NUEVO = "nuevo", "Nuevo"
        MIXTO = "mixto", "Mixto"
        PENDIENTE = "pendiente", "Pendiente"

    empresa = models.ForeignKey(
        Empresa, on_delete=models.CASCADE, related_name="resoluciones_elementos"
    )
    ejecucion = models.ForeignKey(
        EjecucionAnalisis, on_delete=models.CASCADE, related_name="resoluciones"
    )
    tipo = models.CharField(max_length=20, choices=Tipo.choices)
    elemento_id = models.PositiveBigIntegerField()
    resultado = models.CharField(max_length=20, choices=Resultado.choices)

    objects = TenantManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("ejecucion", "tipo", "elemento_id"),
                name="resolucion_elemento_unica_por_diagnostico",
            )
        ]
        verbose_name = "resolución de elemento"
        verbose_name_plural = "resoluciones de elementos"

    def save(self, *args, **kwargs):
        _check_parent_empresa(self, "ejecucion")
        super().save(*args, **kwargs)
