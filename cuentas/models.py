"""Models for company accounts and platform users."""

from django.contrib.auth.models import AbstractUser
from django.db import models

from .managers import TenantUserManager


class Empresa(models.Model):
    """A company registered on the platform; the tenant all data belongs to."""

    nombre = models.CharField(max_length=200, unique=True)
    categoria = models.CharField(max_length=200, blank=True)

    class Meta:
        verbose_name = "empresa"
        verbose_name_plural = "empresas"

    def __str__(self):
        return self.nombre


class Usuario(AbstractUser):
    """Platform user, belonging to exactly one Empresa.

    Extending AbstractUser keeps Django's authentication, password handling
    and admin integration. Permissions are not per user: every user of a
    company has the same access to that company's data.
    """

    empresa = models.ForeignKey(
        Empresa, on_delete=models.CASCADE, related_name="usuarios"
    )

    objects = TenantUserManager()

    def __str__(self):
        return f"{self.username} ({self.empresa.nombre})"
