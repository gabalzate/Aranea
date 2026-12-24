"""Tenant-scoped molecular screening requests and imported pair results."""

import uuid

from django.db import models

from cuentas.managers import TenantManager
from cuentas.models import Empresa
from productos.models import Version


def _package_id():
    return str(uuid.uuid4())


def _parametros_predeterminados():
    return {
        "funciones_puntuacion": ["vina", "vinardo"],
        "semillas": [1],
        "exhaustividad": 8,
    }


class SolicitudCribado(models.Model):
    """One owner-initiated screening request for a frozen version."""

    class Estado(models.TextChoices):
        SOLICITADA = "solicitada", "Solicitada"
        EXPORTADA = "exportada", "Exportada"
        EN_EJECUCION_EXTERNA = "en_ejecucion_externa", "En ejecución externa"
        IMPORTADA = "importada", "Importada"
        VERIFICADA = "verificada", "Verificada"

    empresa = models.ForeignKey(
        Empresa, on_delete=models.CASCADE, related_name="solicitudes_cribado"
    )
    version = models.ForeignKey(
        Version, on_delete=models.CASCADE, related_name="solicitudes_cribado"
    )
    candidato = models.TextField()
    package_id = models.CharField(max_length=64, unique=True, default=_package_id)
    estado = models.CharField(
        max_length=30, choices=Estado.choices, default=Estado.SOLICITADA
    )
    fecha = models.DateTimeField(auto_now_add=True)
    parametros = models.JSONField(default=_parametros_predeterminados)
    ligandos = models.JSONField(default=list, blank=True)
    dianas = models.JSONField(default=list, blank=True)
    checksum_resultados = models.CharField(max_length=64, blank=True)

    objects = TenantManager()

    def __str__(self):
        return f"Cribado {self.package_id} ({self.estado})"

    def save(self, *args, **kwargs):
        if self.version_id is not None:
            if self.version.empresa_id != self.empresa_id:
                raise ValueError(
                    "La versión debe pertenecer a la misma empresa que la solicitud."
                )
            if self.version.estado != Version.Estado.CONGELADA:
                raise ValueError(
                    "La solicitud de cribado debe usar una versión congelada."
                )
        super().save(*args, **kwargs)

    def transition_to(self, new_estado):
        """Advance through the screening lifecycle without skipping states."""
        allowed = {
            self.Estado.SOLICITADA: {self.Estado.EXPORTADA},
            self.Estado.EXPORTADA: {self.Estado.EN_EJECUCION_EXTERNA},
            self.Estado.EN_EJECUCION_EXTERNA: {self.Estado.IMPORTADA},
            self.Estado.IMPORTADA: {self.Estado.VERIFICADA},
            self.Estado.VERIFICADA: set(),
        }
        if new_estado not in allowed.get(self.estado, set()):
            raise ValueError(
                f"La transición de {self.estado} a {new_estado} no es válida."
            )
        self.estado = new_estado
        self.save(update_fields=["estado"])


class ParCribado(models.Model):
    """One compound/target score imported from an external screening run."""

    class FuncionPuntuacion(models.TextChoices):
        VINA = "vina", "Vina"
        VINARDO = "vinardo", "Vinardo"

    class VeredictoRedocking(models.TextChoices):
        ACIERTA_PRIMERA = "acierta_primera", "Acierta en primera posición"
        POSICION_NO_PRIMERA = "posicion_no_primera", "Posición no primera"
        NO_REPRODUCE = "no_reproduce", "No reproduce"

    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        IMPORTADO = "importado", "Importado"
        VERIFICADO = "verificado", "Verificado"

    solicitud = models.ForeignKey(
        SolicitudCribado, on_delete=models.CASCADE, related_name="pares"
    )
    empresa = models.ForeignKey(
        Empresa, on_delete=models.CASCADE, related_name="pares_cribado"
    )
    compuesto = models.TextField()
    diana = models.CharField(max_length=20)
    puntuacion = models.DecimalField(
        max_digits=10, decimal_places=4, null=True, blank=True
    )
    funcion_puntuacion = models.CharField(
        max_length=10, choices=FuncionPuntuacion.choices
    )
    semilla = models.IntegerField(null=True, blank=True)
    exhaustividad = models.IntegerField(null=True, blank=True)
    veredicto_redocking = models.CharField(
        max_length=30, choices=VeredictoRedocking.choices, blank=True
    )
    estado = models.CharField(
        max_length=20, choices=Estado.choices, default=Estado.PENDIENTE
    )

    objects = TenantManager()

    def __str__(self):
        return f"{self.compuesto} / {self.diana} ({self.funcion_puntuacion})"

    def save(self, *args, **kwargs):
        if (
            self.solicitud_id is not None
            and self.solicitud.empresa_id != self.empresa_id
        ):
            raise ValueError(
                "La solicitud debe pertenecer a la misma empresa que el par."
            )
        super().save(*args, **kwargs)
