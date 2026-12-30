"""Models for analysis executions, assertions and report reviews.

Every model has a non-null empresa foreign key and uses TenantManager. Child
records validate their parent links on save(); QuerySet.update(), bulk_create()
and raw SQL bypass that application-level guard.
"""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from cuentas.managers import TenantManager
from cuentas.models import Empresa
from ontologia.models import VersionOntologia
from productos.models import Operacion, Version


def _check_parent_empresa(record, parent_field_name):
    """Reject a parent link that crosses companies."""
    parent = getattr(record, parent_field_name)
    if (
        record.empresa_id is not None
        and parent is not None
        and parent.empresa_id != record.empresa_id
    ):
        raise ValueError(
            f"The {parent_field_name} belongs to a different empresa; a "
            f"{record.__class__.__name__} cannot be attached to another "
            "company's record."
        )


def _transition_estado(record, new_estado, allowed_transitions):
    """Validate and persist one state-machine transition."""
    if new_estado not in allowed_transitions.get(record.estado, set()):
        raise ValueError(
            f"Invalid transition from {record.estado!r} to {new_estado!r} "
            f"for {record.__class__.__name__}."
        )
    record.estado = new_estado
    record.save(update_fields=["estado"])


class EjecucionAnalisis(models.Model):
    """One analysis run for a frozen product version (specs S3, S5 and S6)."""

    class Tipo(models.TextChoices):
        DIAGNOSTICO = "diagnostico", "Diagnosis"
        COMPOSICION = "composicion", "Composition"
        MEJORAS = "mejoras", "Improvements"
        ATRIBUTOS = "atributos", "Attributes"

    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pending"
        EJECUTANDO = "ejecutando", "Running"
        FALLIDA = "fallida", "Failed"
        COMPLETADA = "completada", "Completed"

    class Origen(models.TextChoices):
        CLIENTE = "cliente", "Client"
        EVALUACION = "evaluacion", "Evaluation"
        DEMO = "demo", "Demo"

    empresa = models.ForeignKey(
        Empresa, on_delete=models.CASCADE, related_name="ejecuciones_analisis"
    )
    version = models.ForeignKey(
        Version, on_delete=models.CASCADE, related_name="ejecuciones_analisis"
    )
    version_ontologia = models.ForeignKey(
        VersionOntologia,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="ejecuciones_analisis",
    )
    tipo = models.CharField(
        max_length=20, choices=Tipo.choices, default=Tipo.DIAGNOSTICO
    )
    estado = models.CharField(
        max_length=20, choices=Estado.choices, default=Estado.PENDIENTE
    )
    origen = models.CharField(
        max_length=20, choices=Origen.choices, default=Origen.CLIENTE
    )
    fecha = models.DateTimeField(auto_now_add=True)
    # Snapshot at submission. Earlier executions have no trustworthy model ID.
    modelo_investigacion = models.CharField(max_length=128, null=True, editable=False)
    intentos = models.PositiveIntegerField(default=0)
    detalle_fallo = models.TextField(blank=True)

    objects = TenantManager()

    class Meta:
        verbose_name = "ejecucion de analisis"
        verbose_name_plural = "ejecuciones de analisis"

    def __str__(self):
        return f"{self.get_tipo_display()} #{self.pk}"

    def save(self, *args, **kwargs):
        _check_parent_empresa(self, "version")
        super().save(*args, **kwargs)

    def transition_to(self, new_estado):
        """Move through the execution states, allowing retries after failure."""
        allowed = {
            self.Estado.PENDIENTE: {self.Estado.EJECUTANDO},
            self.Estado.EJECUTANDO: {
                self.Estado.FALLIDA,
                self.Estado.COMPLETADA,
            },
            self.Estado.FALLIDA: {self.Estado.EJECUTANDO},
            self.Estado.COMPLETADA: set(),
        }
        _transition_estado(self, new_estado, allowed)


class PilotSearch(models.Model):
    """Checkpoint privado de una búsqueda pública completada."""

    empresa = models.ForeignKey(Empresa, on_delete=models.CASCADE)
    version = models.ForeignKey(Version, on_delete=models.CASCADE)
    ejecucion = models.ForeignKey(EjecucionAnalisis, on_delete=models.CASCADE)
    operacion = models.ForeignKey(Operacion, on_delete=models.CASCADE)
    source = models.CharField(max_length=32)
    topic = models.CharField(max_length=100)
    limit = models.PositiveSmallIntegerField()
    results = models.JSONField()

    objects = TenantManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("empresa", "version", "ejecucion", "operacion", "source", "topic", "limit"),
                name="unique_pilot_search",
            )
        ]

    def save(self, *args, **kwargs):
        for parent in ("version", "ejecucion", "operacion"):
            _check_parent_empresa(self, parent)
        if self.version_id != self.ejecucion.version_id or self.version_id != self.operacion.version_id:
            raise ValueError("Versión incompatible.")
        super().save(*args, **kwargs)


class Aseveracion(models.Model):
    """A claim, its evidence and its review layers (specs S3, S4 and S6)."""

    class Procedencia(models.TextChoices):
        DECLARADA = "declarada", "Declared"
        BIBLIOGRAFICA = "bibliografica", "Bibliographic"
        CALCULADA = "calculada", "Calculated"
        ESTIMADA = "estimada", "Estimated"
        MEDIDA = "medida", "Measured"

    class Certeza(models.TextChoices):
        CONFIRMADA = "confirmada", "Confirmed"
        PROBABLE = "probable", "Probable"
        PLAUSIBLE = "plausible", "Plausible"
        HIPOTESIS = "hipotesis", "Hypothesis"
        DESCARTADA = "descartada", "Discarded"

    class Revision(models.TextChoices):
        PENDIENTE = "pendiente", "Pending"
        VERIFICADA = "verificada", "Verified"
        OBSERVADA = "observada", "Observed"
        NO_APLICA = "no_aplica", "Not applicable"

    class Verificacion(models.TextChoices):
        VERIFIED = "verified", "Verified"
        MISMATCH = "mismatch", "Mismatch"
        PENDING = "pending", "Pending"

    empresa = models.ForeignKey(
        Empresa, on_delete=models.CASCADE, related_name="aseveraciones"
    )
    ejecucion = models.ForeignKey(
        EjecucionAnalisis, on_delete=models.CASCADE, related_name="aseveraciones"
    )
    operacion = models.ForeignKey(
        Operacion,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="aseveraciones",
    )
    texto = models.TextField()
    procedencia = models.CharField(max_length=20, choices=Procedencia.choices)
    certeza = models.CharField(max_length=20, choices=Certeza.choices)
    revision_bibliografica = models.CharField(
        max_length=20, choices=Revision.choices, default=Revision.PENDIENTE
    )
    revision_estructural = models.CharField(
        max_length=20, choices=Revision.choices, default=Revision.NO_APLICA
    )
    revision_mecanistica = models.CharField(
        max_length=20, choices=Revision.choices, default=Revision.NO_APLICA
    )
    fuente_doi = models.CharField(max_length=255, blank=True)
    fuente_pmid = models.CharField(max_length=32, blank=True)
    fuente_titulo = models.CharField(max_length=500, blank=True)
    fuente_url = models.URLField(blank=True)
    fuente_pasaje = models.TextField(blank=True)
    verificacion = models.CharField(
        max_length=20, choices=Verificacion.choices, blank=True
    )
    apoyos = models.ManyToManyField(
        "self", symmetrical=False, blank=True, related_name="dependientes"
    )

    objects = TenantManager()

    class Meta:
        verbose_name = "aseveracion"
        verbose_name_plural = "aseveraciones"

    def __str__(self):
        return self.texto[:80]

    def save(self, *args, **kwargs):
        _check_parent_empresa(self, "ejecucion")
        _check_parent_empresa(self, "operacion")
        super().save(*args, **kwargs)

    def certeza_efectiva(self):
        """Return the least certainty among this assertion and its supports."""
        order = {
            self.Certeza.CONFIRMADA: 0,
            self.Certeza.PROBABLE: 1,
            self.Certeza.PLAUSIBLE: 2,
            self.Certeza.HIPOTESIS: 3,
            self.Certeza.DESCARTADA: 4,
        }
        certezas = [self.certeza, *self.apoyos.values_list("certeza", flat=True)]
        return max(certezas, key=order.__getitem__)


class FuenteAseveracion(models.Model):
    """Immutable source observation; only informes.fuentes inserts sets."""

    class Acceso(models.TextChoices):
        METADATOS = "metadatos", "Metadata only"
        RESUMEN = "resumen", "Abstract"
        TEXTO_COMPLETO = "texto_completo", "Full text"

    empresa = models.ForeignKey(Empresa, on_delete=models.CASCADE, related_name="+")
    aseveracion = models.ForeignKey(
        Aseveracion, on_delete=models.CASCADE, related_name="fuentes"
    )
    # Bind the observation to its original scope even if parents are reassigned.
    ejecucion = models.ForeignKey(
        EjecucionAnalisis, on_delete=models.CASCADE, related_name="+"
    )
    version = models.ForeignKey(Version, on_delete=models.CASCADE, related_name="+")
    identificador = models.CharField(max_length=400)
    version_fuente = models.CharField(max_length=128)
    acceso = models.CharField(max_length=20, choices=Acceso.choices)
    ubicacion = models.TextField(blank=True)
    pasaje = models.TextField(blank=True)
    alimento = models.TextField(blank=True)
    tratamiento = models.TextField(blank=True)
    resultado = models.TextField(blank=True)
    limites = models.TextField(blank=True)
    verificacion = models.CharField(
        max_length=20, choices=Aseveracion.Verificacion.choices,
        default=Aseveracion.Verificacion.PENDING,
    )
    respaldo = models.CharField(max_length=32, default="sin_evaluar", editable=False)
    aplicabilidad = models.CharField(max_length=32, default="sin_evaluar", editable=False)

    objects = TenantManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["aseveracion", "identificador", "version_fuente"],
                name="unique_claim_source_version",
            ),
            models.CheckConstraint(
                condition=models.Q(respaldo="sin_evaluar", aplicabilidad="sin_evaluar"),
                name="source_not_assessed",
            ),
        ]

    def save(self, *args, **kwargs):
        raise ValidationError("Use guardar_fuentes para registrar las fuentes.")

    def delete(self, *args, **kwargs):
        raise ValidationError("Las fuentes registradas son inmutables.")


class DependenciaAseveracion(models.Model):
    """A published assertion's dependency and its value at capture time."""

    class Tipo(models.TextChoices):
        OPERACION = "operacion", "Operación"
        PARAMETRO = "parametro", "Parámetro"
        INGREDIENTE = "ingrediente", "Ingrediente"

    empresa = models.ForeignKey(
        Empresa,
        on_delete=models.CASCADE,
        related_name="dependencias_aseveracion",
    )
    aseveracion = models.ForeignKey(
        Aseveracion,
        on_delete=models.CASCADE,
        related_name="dependencias",
    )
    tipo = models.CharField(max_length=20, choices=Tipo.choices)
    elemento_id = models.PositiveBigIntegerField()
    valor_snapshot = models.TextField(blank=True)

    objects = TenantManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("aseveracion", "tipo", "elemento_id"),
                name="dependencia_aseveracion_elemento_unico",
            )
        ]
        verbose_name = "dependencia de aseveracion"
        verbose_name_plural = "dependencias de aseveraciones"

    def __str__(self):
        return f"{self.get_tipo_display()} de aseveración {self.aseveracion_id}"

    def save(self, *args, **kwargs):
        _check_parent_empresa(self, "aseveracion")
        super().save(*args, **kwargs)


class ReutilizacionConclusion(models.Model):
    """The reuse decision for one source assertion and derived version."""

    class Estado(models.TextChoices):
        REUTILIZADA = "reutilizada", "Reutilizada"
        REABIERTA = "reabierta", "Reabierta"

    empresa = models.ForeignKey(
        Empresa,
        on_delete=models.CASCADE,
        related_name="reutilizaciones_conclusiones",
    )
    aseveracion_origen = models.ForeignKey(
        Aseveracion,
        on_delete=models.CASCADE,
        related_name="reutilizaciones_como_origen",
    )
    version_nueva = models.ForeignKey(
        Version,
        on_delete=models.CASCADE,
        related_name="reutilizaciones_conclusiones",
    )
    estado = models.CharField(max_length=20, choices=Estado.choices)
    fundamento = models.TextField()
    aseveracion_nueva = models.ForeignKey(
        Aseveracion,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reutilizaciones_como_nueva",
    )

    objects = TenantManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("aseveracion_origen", "version_nueva"),
                name="reutilizacion_aseveracion_version_unica",
            )
        ]
        verbose_name = "reutilizacion de conclusion"
        verbose_name_plural = "reutilizaciones de conclusiones"

    def __str__(self):
        return (
            f"Aseveración {self.aseveracion_origen_id} en "
            f"{self.version_nueva}: {self.get_estado_display()}"
        )

    def save(self, *args, **kwargs):
        _check_parent_empresa(self, "aseveracion_origen")
        _check_parent_empresa(self, "version_nueva")
        _check_parent_empresa(self, "aseveracion_nueva")
        super().save(*args, **kwargs)


class EdicionAseveracion(models.Model):
    """An immutable audit record of one reviewer correction (spec S1)."""

    empresa = models.ForeignKey(
        Empresa, on_delete=models.CASCADE, related_name="ediciones_aseveracion"
    )
    aseveracion = models.ForeignKey(
        Aseveracion, on_delete=models.CASCADE, related_name="ediciones"
    )
    revisor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="ediciones_aseveracion",
    )
    texto_anterior = models.TextField()
    texto_nuevo = models.TextField()
    motivo = models.TextField()
    fecha = models.DateTimeField(auto_now_add=True)

    objects = TenantManager()

    class Meta:
        ordering = ["-fecha", "-pk"]
        verbose_name = "edicion de aseveracion"
        verbose_name_plural = "ediciones de aseveracion"

    def __str__(self):
        return f"Edit of assertion {self.aseveracion_id} at {self.fecha}"

    def save(self, *args, **kwargs):
        _check_parent_empresa(self, "aseveracion")
        super().save(*args, **kwargs)


class RevisionInforme(models.Model):
    """A DatosCol review of one analysis report (specs S3, S5 and S6)."""

    class Estado(models.TextChoices):
        EN_COLA = "en_cola", "Queued"
        EN_REVISION = "en_revision", "In review"
        DEVUELTA = "devuelta", "Returned"
        PUBLICADA = "publicada", "Published"
        SUSTITUIDA = "sustituida", "Replaced"
        INVALIDADA = "invalidada", "Invalidated"

    empresa = models.ForeignKey(
        Empresa, on_delete=models.CASCADE, related_name="revisiones_informe"
    )
    ejecucion = models.ForeignKey(
        EjecucionAnalisis, on_delete=models.CASCADE, related_name="revisiones"
    )
    estado = models.CharField(
        max_length=20, choices=Estado.choices, default=Estado.EN_COLA
    )
    revisor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="revisiones_informe",
    )
    fecha_decision = models.DateTimeField(null=True, blank=True)
    motivo = models.TextField(blank=True)

    objects = TenantManager()

    class Meta:
        verbose_name = "revision de informe"
        verbose_name_plural = "revisiones de informe"

    def __str__(self):
        return f"Review #{self.pk} ({self.estado})"

    def save(self, *args, **kwargs):
        _check_parent_empresa(self, "ejecucion")
        super().save(*args, **kwargs)

    def transition_to(self, new_estado):
        """Move through en_cola -> en_revision -> a terminal review state."""
        allowed = {
            self.Estado.EN_COLA: {self.Estado.EN_REVISION},
            self.Estado.EN_REVISION: {
                self.Estado.DEVUELTA,
                self.Estado.PUBLICADA,
                self.Estado.SUSTITUIDA,
                self.Estado.INVALIDADA,
            },
            self.Estado.DEVUELTA: set(),
            self.Estado.PUBLICADA: set(),
            self.Estado.SUSTITUIDA: set(),
            self.Estado.INVALIDADA: set(),
        }
        _transition_estado(self, new_estado, allowed)
