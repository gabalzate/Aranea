"""Tenant-scoped distributor evidence sheets and their approval lifecycle."""

from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone

from cuentas.managers import TenantManager
from cuentas.models import Empresa
from informes.models import RevisionInforme


class FichaEvidencia(models.Model):
    """A branded, approved view of one published report revision (S4, S5)."""

    class Estado(models.TextChoices):
        EN_REVISION = "en_revision", "En revisión"
        APROBADA_VIGENTE = "aprobada_vigente", "Aprobada y vigente"
        SUSPENDIDA_INVALIDACION = "suspendida_invalidacion", "Suspendida"
        SUSTITUIDA = "sustituida", "Sustituida"

    empresa = models.ForeignKey(
        Empresa,
        on_delete=models.CASCADE,
        related_name="fichas_evidencia",
    )
    revision = models.ForeignKey(
        RevisionInforme,
        on_delete=models.CASCADE,
        related_name="fichas_evidencia",
    )
    estado = models.CharField(
        max_length=30,
        choices=Estado.choices,
        default=Estado.EN_REVISION,
    )
    color_primario = models.CharField(
        max_length=7,
        default="#4A5568",
        validators=[
            RegexValidator(
                regex=r"^#[0-9A-Fa-f]{6}$",
                message="Introduce un color hexadecimal de seis dígitos, como #4A5568.",
            )
        ],
    )
    aprobada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="fichas_evidencia_aprobadas",
    )
    fecha_aprobacion = models.DateTimeField(null=True, blank=True)
    fecha_primera_descarga = models.DateTimeField(null=True, blank=True)

    objects = TenantManager()

    class Meta:
        verbose_name = "ficha de evidencia"
        verbose_name_plural = "fichas de evidencia"

    def __str__(self):
        return f"Ficha de evidencia #{self.pk} ({self.estado})"

    def save(self, *args, **kwargs):
        if self.revision_id is not None:
            if self.revision.empresa_id != self.empresa_id:
                raise ValueError(
                    "La revisión debe pertenecer a la misma empresa que la ficha."
                )
            if self.revision.estado != RevisionInforme.Estado.PUBLICADA:
                raise ValueError("La revisión del informe debe estar publicada.")
        super().save(*args, **kwargs)

    def _check_transition(self, new_estado):
        allowed = {
            self.Estado.EN_REVISION: {self.Estado.APROBADA_VIGENTE},
            self.Estado.APROBADA_VIGENTE: {
                self.Estado.SUSPENDIDA_INVALIDACION,
                self.Estado.SUSTITUIDA,
            },
            self.Estado.SUSPENDIDA_INVALIDACION: set(),
            self.Estado.SUSTITUIDA: set(),
        }
        if new_estado not in allowed.get(self.estado, set()):
            raise ValueError(
                f"La transición de {self.estado} a {new_estado} no es válida."
            )

    def transition_to(self, new_estado):
        """Move through en_revision -> aprobada_vigente -> terminal states."""
        self._check_transition(new_estado)
        self.estado = new_estado
        self.save(update_fields=["estado"])

    def approve(self, user):
        """Approve the current text and record the DatosCol audit fields."""
        self._check_transition(self.Estado.APROBADA_VIGENTE)
        self.estado = self.Estado.APROBADA_VIGENTE
        self.aprobada_por = user
        self.fecha_aprobacion = timezone.now()
        self.save(
            update_fields=["estado", "aprobada_por", "fecha_aprobacion"]
        )

    def suspend(self):
        """Invalidate an approved sheet and lock subsequent downloads."""
        self.transition_to(self.Estado.SUSPENDIDA_INVALIDACION)
