"""Shared, DatosCol-managed structured acervo models (Level 2)."""

from django.db import models


class TipoOperacion(models.Model):
    """An operation type recognized by the ontology."""

    nombre = models.CharField(max_length=200)
    efectos_esperados = models.TextField()
    parametros_descriptivos = models.TextField()

    class Meta:
        verbose_name = "tipo de operación"
        verbose_name_plural = "tipos de operación"

    def __str__(self):
        return self.nombre


class Compuesto(models.Model):
    """A reusable chemical compound."""

    nombre = models.CharField(max_length=200)
    pubchem_id = models.CharField(
        "identificador PubChem", max_length=50, blank=True
    )
    smiles = models.TextField("SMILES", blank=True)
    masa = models.DecimalField(
        max_digits=14, decimal_places=6, null=True, blank=True
    )
    torsiones = models.IntegerField(null=True, blank=True)

    class Meta:
        verbose_name = "compuesto"
        verbose_name_plural = "compuestos"

    def __str__(self):
        return self.nombre


class FamiliaCompuesto(models.Model):
    """A chemical family and its membership criteria."""

    nombre = models.CharField(max_length=200)
    criterio_pertenencia = models.TextField()
    compuestos = models.ManyToManyField(
        Compuesto, related_name="familias", blank=True
    )

    class Meta:
        verbose_name = "familia de compuestos"
        verbose_name_plural = "familias de compuestos"

    def __str__(self):
        return self.nombre


class Estructura3D(models.Model):
    """A compound structure prepared for calculation."""

    class EstadoVerificacion(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        VERIFICADA = "verificada", "Verificada"

    compuesto = models.ForeignKey(
        Compuesto, on_delete=models.CASCADE, related_name="estructuras_3d"
    )
    fuente = models.CharField(max_length=200)
    metodo_obtencion = models.CharField(max_length=200)
    estado_verificacion = models.CharField(
        max_length=20,
        choices=EstadoVerificacion.choices,
        default=EstadoVerificacion.PENDIENTE,
    )

    class Meta:
        verbose_name = "estructura 3D"
        verbose_name_plural = "estructuras 3D"

    def __str__(self):
        return f"{self.compuesto} ({self.fuente})"


class OrigenCompuesto(models.Model):
    """A general mechanism by which a compound enters a product."""

    nombre = models.CharField(max_length=200)
    condiciones_necesarias = models.TextField()

    class Meta:
        verbose_name = "origen de compuesto"
        verbose_name_plural = "orígenes de compuestos"

    def __str__(self):
        return self.nombre


class TransformacionCompuesto(models.Model):
    """The effect of an operation on a compound."""

    class Tipo(models.TextChoices):
        CONSERVA = "conserva", "Conserva"
        PIERDE = "pierde", "Pierde"
        TRANSFORMA = "transforma", "Transforma"
        CONCENTRA = "concentra", "Concentra"
        GENERA = "genera", "Genera"

    tipo = models.CharField(max_length=20, choices=Tipo.choices)
    condiciones = models.TextField()
    compuesto_origen = models.ForeignKey(
        Compuesto,
        on_delete=models.CASCADE,
        related_name="transformaciones_como_origen",
    )
    compuesto_destino = models.ForeignKey(
        Compuesto,
        on_delete=models.CASCADE,
        related_name="transformaciones_como_destino",
        null=True,
        blank=True,
    )

    class Meta:
        verbose_name = "transformación de compuesto"
        verbose_name_plural = "transformaciones de compuestos"

    def __str__(self):
        destino = self.compuesto_destino or "sin compuesto destino"
        return f"{self.compuesto_origen} → {destino} ({self.get_tipo_display()})"


class Diana(models.Model):
    """A human protein that a compound could act on."""

    nombre = models.CharField(max_length=200)
    funcion = models.TextField()
    compartimento = models.TextField()
    motivo_eleccion = models.TextField()

    class Meta:
        verbose_name = "diana"
        verbose_name_plural = "dianas"

    def __str__(self):
        return self.nombre


class EstructuraDiana(models.Model):
    """An experimental structure of a target."""

    diana = models.ForeignKey(
        Diana, on_delete=models.CASCADE, related_name="estructuras"
    )
    pdb_id = models.CharField("código PDB", max_length=20)
    resolucion = models.DecimalField(
        max_digits=8, decimal_places=3, null=True, blank=True
    )
    ligando_cocristalizado = models.CharField(max_length=200, blank=True)
    cofactores_retirados = models.TextField(blank=True)

    class Meta:
        verbose_name = "estructura de diana"
        verbose_name_plural = "estructuras de dianas"

    def __str__(self):
        return f"{self.diana} ({self.pdb_id})"


class CajaBusqueda(models.Model):
    """A search region defined for a target structure."""

    estructura = models.ForeignKey(
        EstructuraDiana, on_delete=models.CASCADE, related_name="cajas_busqueda"
    )
    centro = models.JSONField()
    lado = models.DecimalField(max_digits=8, decimal_places=3)
    regla_aplicada = models.TextField()

    class Meta:
        verbose_name = "caja de búsqueda"
        verbose_name_plural = "cajas de búsqueda"

    def __str__(self):
        return f"Caja de búsqueda para {self.estructura}"


class ControlRedocking(models.Model):
    """Validation of a search box and screening method."""

    class Veredicto(models.TextChoices):
        ACIERTA_PRIMERA = "acierta_primera", "Acierta en primera propuesta"
        POSICION_NO_PRIMERA = (
            "posicion_no_primera",
            "Encuentra la posición pero no la puntúa primera",
        )
        NO_REPRODUCE = "no_reproduce", "No la reproduce"

    estructura = models.ForeignKey(
        EstructuraDiana,
        on_delete=models.CASCADE,
        related_name="controles_redocking",
    )
    rmsd = models.DecimalField(
        "RMSD", max_digits=8, decimal_places=4, null=True, blank=True
    )
    veredicto = models.CharField(max_length=30, choices=Veredicto.choices)
    acierta_primera_propuesta = models.BooleanField(default=False)

    class Meta:
        verbose_name = "control de redocking"
        verbose_name_plural = "controles de redocking"

    def __str__(self):
        return f"Control de {self.estructura}: {self.get_veredicto_display()}"


class MetodoCribado(models.Model):
    """Parameters and reading rules for a screening campaign."""

    software = models.CharField(max_length=200)
    version = models.CharField(max_length=100)
    funciones_puntuacion = models.TextField()
    criterio_empate = models.TextField()
    lectura_por_estratos = models.TextField()

    class Meta:
        verbose_name = "método de cribado"
        verbose_name_plural = "métodos de cribado"

    def __str__(self):
        return f"{self.software} {self.version}"


class MotivoExclusion(models.Model):
    """A reusable reason for excluding a compound or target."""

    tipo = models.CharField(max_length=200)
    explicacion = models.TextField()

    class Meta:
        verbose_name = "motivo de exclusión"
        verbose_name_plural = "motivos de exclusión"

    def __str__(self):
        return self.tipo


class NormaAplicable(models.Model):
    """A regulatory article that conditions a claim."""

    norma = models.CharField(max_length=200)
    articulo = models.CharField(max_length=100)
    condicion = models.TextField()
    umbral = models.TextField()
    tarifa = models.TextField(blank=True)

    class Meta:
        verbose_name = "norma aplicable"
        verbose_name_plural = "normas aplicables"

    def __str__(self):
        return f"{self.norma}, {self.articulo}"


class Referencia(models.Model):
    """An identifiable scientific or official publication."""

    class EstadoVerificacion(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        VERIFICADA = "verificada", "Verificada"

    doi = models.CharField("DOI", max_length=255, blank=True)
    pmid = models.CharField("PMID", max_length=50, blank=True)
    identificador_oficial = models.CharField(max_length=255, blank=True)
    edicion = models.CharField(max_length=100, blank=True)
    cita = models.TextField()
    estado_verificacion = models.CharField(
        max_length=20,
        choices=EstadoVerificacion.choices,
        default=EstadoVerificacion.PENDIENTE,
    )

    class Meta:
        verbose_name = "referencia"
        verbose_name_plural = "referencias"

    def __str__(self):
        return self.doi or self.pmid or self.identificador_oficial or self.cita


class ParametroRango(models.Model):
    """A sourced parameter range with explicit applicability."""

    nombre_parametro = models.CharField(max_length=200)
    unidad = models.CharField(max_length=100)
    valor_min = models.DecimalField(
        max_digits=14, decimal_places=6, null=True, blank=True
    )
    valor_max = models.DecimalField(
        max_digits=14, decimal_places=6, null=True, blank=True
    )
    fuente = models.CharField(max_length=200)
    vigencia = models.DateField(null=True, blank=True)
    condiciones_aplicacion = models.TextField()
    aprobado = models.BooleanField(default=False)

    class Meta:
        verbose_name = "rango de parámetro"
        verbose_name_plural = "rangos de parámetros"

    def __str__(self):
        return f"{self.nombre_parametro} ({self.unidad})"
