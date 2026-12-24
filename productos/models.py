"""Models for products, formula versions, ingredients and process steps.

Every model carries a non-null `empresa` foreign key and uses TenantManager
from cuentas, so all reads and writes for company users go through
objects.for_user(user) and only ever reach the user's own company's data
(spec S5). Child models additionally validate on save() that their empresa
matches their parent's. This application-level guard does not run for
QuerySet.update(), bulk_create() or raw SQL; those paths bypass save().
"""

from django.db import models, transaction

from cuentas.managers import TenantManager
from cuentas.models import Empresa


def _check_parent_empresa(record, parent_field_name):
    """Reject a parent link that crosses empresas.

    Called from save() with the name of each parent foreign key; raises
    ValueError with a clear message when the parent belongs to a different
    empresa than the record itself. A record without an empresa is left to
    the database's NOT NULL constraint.
    """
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


class Producto(models.Model):
    """A commercial product reference of a company (spec S4)."""

    nombre = models.CharField(max_length=200)
    categoria = models.CharField(max_length=200)
    objetivo = models.CharField(max_length=200)
    empresa = models.ForeignKey(
        Empresa, on_delete=models.CASCADE, related_name="productos"
    )

    objects = TenantManager()

    class Meta:
        verbose_name = "producto"
        verbose_name_plural = "productos"

    def __str__(self):
        return self.nombre


class Version(models.Model):
    """A formula/process version of a product (spec S4).

    Only `borrador` (draft) versions are created by this app's code; the
    frozen and archived states exist for later stages of the workflow.
    """

    class Estado(models.TextChoices):
        BORRADOR = "borrador", "Borrador"
        CONGELADA = "congelada", "Congelada"
        ARCHIVADA = "archivada", "Archivada"

    numero = models.PositiveIntegerField()
    estado = models.CharField(
        max_length=20, choices=Estado.choices, default=Estado.BORRADOR
    )
    fecha = models.DateField()
    version_origen = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="versiones_derivadas",
    )
    cambios = models.TextField(blank=True)
    producto = models.ForeignKey(
        Producto, on_delete=models.CASCADE, related_name="versiones"
    )
    empresa = models.ForeignKey(
        Empresa, on_delete=models.CASCADE, related_name="versiones"
    )

    objects = TenantManager()

    class Meta:
        verbose_name = "version"
        verbose_name_plural = "versiones"

    def __str__(self):
        return f"{self.producto} v{self.numero}"

    def save(self, *args, **kwargs):
        _check_parent_empresa(self, "producto")
        _check_parent_empresa(self, "version_origen")
        super().save(*args, **kwargs)

    def renumber_operations(self):
        """Renumber this version's operations to consecutive positions from 1.

        Keeps the current relative order (by `orden`, then by primary key
        for ties) and only writes the operations whose position changes.
        """
        with transaction.atomic():
            operations = self.operaciones.order_by("orden", "pk")
            for position, operation in enumerate(operations, start=1):
                if operation.orden != position:
                    operation.orden = position
                    operation.save(update_fields=["orden"])


class Ingrediente(models.Model):
    """A raw material declared in a version (spec S4).

    cantidad, unidad and proveedor are optional.
    """

    nombre = models.CharField(max_length=200)
    cantidad = models.DecimalField(
        max_digits=10, decimal_places=3, null=True, blank=True
    )
    unidad = models.CharField(max_length=200, blank=True)
    proveedor = models.CharField(max_length=200, blank=True)
    es_de_maquila = models.BooleanField(default=False)
    version = models.ForeignKey(
        Version, on_delete=models.CASCADE, related_name="ingredientes"
    )
    empresa = models.ForeignKey(
        Empresa, on_delete=models.CASCADE, related_name="ingredientes"
    )

    objects = TenantManager()

    class Meta:
        verbose_name = "ingrediente"
        verbose_name_plural = "ingredientes"

    def __str__(self):
        return self.nombre

    def save(self, *args, **kwargs):
        _check_parent_empresa(self, "version")
        super().save(*args, **kwargs)


class Operacion(models.Model):
    """A step of the transformation process of a version (spec S4, S9, S10).

    `tipo` is a short operation type (for example "fermentación") and is
    optional for the owner (spec S10): the owner describes the step in
    their own words in `descripcion` and may leave `tipo` empty; the step
    is then shown as unclassified and ARANEA proposes a type from the
    description in a later unit. The column stays non-null and stores an
    empty string for unclassified steps, so existing data never changes.
    `descripcion` is the optional free description of the step (spec S9).
    `orden` is the position of the step among the version's operations.
    `ejecutada_por_tercero` marks the maquila steps; `datos_aproximados`
    marks steps whose parameters come from a bibliographic estimate.
    """

    tipo = models.TextField(blank=True)
    descripcion = models.TextField(blank=True)
    orden = models.PositiveIntegerField()
    ejecutada_por_tercero = models.BooleanField(default=False)
    datos_aproximados = models.BooleanField(default=False)
    version = models.ForeignKey(
        Version, on_delete=models.CASCADE, related_name="operaciones"
    )
    empresa = models.ForeignKey(
        Empresa, on_delete=models.CASCADE, related_name="operaciones"
    )

    objects = TenantManager()

    class Meta:
        verbose_name = "operacion"
        verbose_name_plural = "operaciones"

    def __str__(self):
        return self.tipo

    def save(self, *args, **kwargs):
        _check_parent_empresa(self, "version")
        super().save(*args, **kwargs)


class Parametro(models.Model):
    """A measurable condition of an operation (spec S4).

    `valor` is nullable and `faltante` marks a parameter whose value is
    still missing.
    """

    nombre = models.CharField(max_length=200)
    unidad = models.CharField(max_length=200)
    valor = models.CharField(max_length=200, null=True, blank=True)
    faltante = models.BooleanField(default=False)
    operacion = models.ForeignKey(
        Operacion, on_delete=models.CASCADE, related_name="parametros"
    )
    empresa = models.ForeignKey(
        Empresa, on_delete=models.CASCADE, related_name="parametros"
    )

    objects = TenantManager()

    class Meta:
        verbose_name = "parametro"
        verbose_name_plural = "parametros"

    def __str__(self):
        return self.nombre

    def save(self, *args, **kwargs):
        _check_parent_empresa(self, "operacion")
        super().save(*args, **kwargs)
