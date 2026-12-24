"""Laboratory registry, tenant-scoped samples and measured results."""

from django.db import models
from django.utils import timezone

from cuentas.managers import TenantManager
from cuentas.models import Empresa
from productos.models import Version


def lab_report_path(instance, filename):
    """Store reports below a company-specific laboratory-report path."""
    return f"informes-laboratorio/empresa-{instance.empresa_id}/{filename}"


class Laboratorio(models.Model):
    """A DatosCol-managed laboratory; billing stays outside the platform."""

    nombre = models.CharField(max_length=200)
    alcance = models.TextField()
    metodos_acreditados = models.TextField()

    class Meta:
        ordering = ["nombre"]
        verbose_name = "laboratorio"
        verbose_name_plural = "laboratorios"

    def __str__(self):
        return self.nombre


class Muestra(models.Model):
    """One sample sent for analysis on a specific product version and lot."""

    class Estado(models.TextChoices):
        SOLICITADA = "solicitada", "Solicitada"
        ENVIADA = "enviada", "Enviada"
        INFORME_CARGADO = "informe_cargado", "Informe cargado"
        VERIFICADO = "verificado", "Verificado"

    empresa = models.ForeignKey(
        Empresa, on_delete=models.CASCADE, related_name="muestras"
    )
    version = models.ForeignKey(
        Version, on_delete=models.CASCADE, related_name="muestras"
    )
    lote = models.TextField()
    laboratorio = models.ForeignKey(
        Laboratorio, on_delete=models.PROTECT, related_name="muestras"
    )
    fecha_envio = models.DateField(null=True, blank=True)
    informe_pdf = models.FileField(upload_to=lab_report_path, blank=True)
    estado = models.CharField(
        max_length=20, choices=Estado.choices, default=Estado.SOLICITADA
    )

    objects = TenantManager()

    class Meta:
        ordering = ["-pk"]
        verbose_name = "muestra"
        verbose_name_plural = "muestras"

    def __str__(self):
        return f"Muestra {self.lote} ({self.estado})"

    def save(self, *args, **kwargs):
        if (
            self.version_id is not None
            and self.version.empresa_id != self.empresa_id
        ):
            raise ValueError(
                "La versión debe pertenecer a la misma empresa que la muestra."
            )
        super().save(*args, **kwargs)

    def _check_transition(self, new_estado):
        allowed = {
            self.Estado.SOLICITADA: {self.Estado.ENVIADA},
            self.Estado.ENVIADA: {self.Estado.INFORME_CARGADO},
            self.Estado.INFORME_CARGADO: {self.Estado.VERIFICADO},
            self.Estado.VERIFICADO: set(),
        }
        if new_estado not in allowed.get(self.estado, set()):
            raise ValueError(
                f"La transición de {self.estado} a {new_estado} no es válida."
            )

    def transition_to(self, new_estado):
        """Advance through the sample lifecycle without skipping states."""
        self._check_transition(new_estado)
        update_fields = ["estado"]
        self.estado = new_estado
        if new_estado == self.Estado.ENVIADA and self.fecha_envio is None:
            self.fecha_envio = timezone.localdate()
            update_fields.append("fecha_envio")
        self.save(update_fields=update_fields)

    def load_report(self, archivo):
        """Attach the validated PDF while advancing from enviada."""
        self._check_transition(self.Estado.INFORME_CARGADO)
        self.informe_pdf = archivo
        self.estado = self.Estado.INFORME_CARGADO
        self.save(update_fields=["informe_pdf", "estado"])


class ResultadoAnalitico(models.Model):
    """One measured analyte result belonging to a company's sample."""

    class Procedencia(models.TextChoices):
        MEDIDA = "medida", "Medida"

    empresa = models.ForeignKey(
        Empresa, on_delete=models.CASCADE, related_name="resultados_analiticos"
    )
    muestra = models.ForeignKey(
        Muestra, on_delete=models.CASCADE, related_name="resultados"
    )
    analito = models.TextField()
    valor = models.DecimalField(max_digits=14, decimal_places=6)
    unidad = models.TextField()
    metodo = models.TextField()
    procedencia = models.CharField(
        max_length=10,
        choices=Procedencia.choices,
        default=Procedencia.MEDIDA,
        editable=False,
    )

    objects = TenantManager()

    class Meta:
        verbose_name = "resultado analítico"
        verbose_name_plural = "resultados analíticos"

    def __str__(self):
        return f"{self.analito}: {self.valor} {self.unidad}"

    def save(self, *args, **kwargs):
        if (
            self.muestra_id is not None
            and self.muestra.empresa_id != self.empresa_id
        ):
            raise ValueError(
                "La muestra debe pertenecer a la misma empresa que el resultado."
            )
        self.procedencia = self.Procedencia.MEDIDA
        super().save(*args, **kwargs)
