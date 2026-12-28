"""Shared, DatosCol-managed structured acervo models (Level 2)."""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from .fields import VectorField


# Dimension of qwen3-embedding. This model-dependent value requires a new
# migration if NAN_EMBEDDING_MODEL changes to a model with another dimension.
EMBEDDING_VECTOR_DIMENSION = 4096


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
    factor_retencion = models.DecimalField(
        max_digits=12, decimal_places=6, null=True, blank=True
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


class VersionOntologia(models.Model):
    """A certifiable snapshot of dynamic ontology changes."""

    class Estado(models.TextChoices):
        CANDIDATA = "candidata", "Candidata"
        ACTIVA = "activa", "Activa"
        RETIRADA = "retirada", "Retirada"

    numero = models.IntegerField(unique=True)
    fecha = models.DateTimeField(auto_now_add=True)
    estado = models.CharField(
        max_length=20, choices=Estado.choices, default=Estado.CANDIDATA
    )
    cambios = models.TextField()
    revisores = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name="versiones_ontologia_revisadas",
        blank=True,
    )

    class Meta:
        ordering = ("numero",)
        verbose_name = "versión de ontología"
        verbose_name_plural = "versiones de ontología"

    def __str__(self):
        return f"Versión {self.numero} ({self.get_estado_display()})"


class ConceptoQuerySet(models.QuerySet):
    """Prevent bulk deletion from bypassing concept retirement."""

    def delete(self):
        if self.filter(estado__in=("activo", "retirado")).exists():
            raise ValidationError(
                "Los conceptos activos o retirados no se pueden eliminar."
            )
        return super().delete()


class Concepto(models.Model):
    """A multilingual concept belonging to one ontology version."""

    class Estado(models.TextChoices):
        CANDIDATO = "candidato", "Candidato"
        ACTIVO = "activo", "Activo"
        RETIRADO = "retirado", "Retirado"

    nombre = models.CharField(max_length=200)
    nombre_canonico_en = models.CharField(max_length=200, blank=True)
    tipo = models.CharField(max_length=100)
    estado = models.CharField(
        max_length=20, choices=Estado.choices, default=Estado.CANDIDATO
    )
    version = models.ForeignKey(
        VersionOntologia, on_delete=models.PROTECT, related_name="conceptos"
    )
    chebi_id = models.CharField("identificador ChEBI", max_length=50, blank=True)
    foodon_id = models.CharField("identificador FoodOn", max_length=50, blank=True)
    po2_id = models.CharField("identificador PO2", max_length=50, blank=True)
    uniprot_id = models.CharField("identificador UniProt", max_length=50, blank=True)
    pdb_id = models.CharField("identificador PDB", max_length=20, blank=True)
    padre = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        related_name="hijos",
        null=True,
        blank=True,
    )

    objects = ConceptoQuerySet.as_manager()

    class Meta:
        verbose_name = "concepto"
        verbose_name_plural = "conceptos"

    def __str__(self):
        return self.nombre

    def delete(self, using=None, keep_parents=False):
        if self.estado in (self.Estado.ACTIVO, self.Estado.RETIRADO):
            raise ValidationError(
                "Los conceptos activos o retirados no se pueden eliminar."
            )
        return super().delete(using=using, keep_parents=keep_parents)


class Sinonimo(models.Model):
    """A Spanish or international synonym for a concept."""

    concepto = models.ForeignKey(
        Concepto, on_delete=models.CASCADE, related_name="sinonimos"
    )
    termino = models.CharField(max_length=200)
    idioma = models.CharField(max_length=10, default="es")

    class Meta:
        verbose_name = "sinónimo"
        verbose_name_plural = "sinónimos"

    def __str__(self):
        return f"{self.termino} ({self.concepto})"


class EmbeddingVector(models.Model):
    """One model-specific embedding owned by either a concept or a synonym."""

    concepto = models.ForeignKey(
        Concepto,
        on_delete=models.CASCADE,
        related_name="embeddings",
        null=True,
        blank=True,
    )
    sinonimo = models.ForeignKey(
        Sinonimo,
        on_delete=models.CASCADE,
        related_name="embeddings",
        null=True,
        blank=True,
    )
    modelo = models.CharField(max_length=200)
    embedding = VectorField(dimensions=EMBEDDING_VECTOR_DIMENSION)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(concepto__isnull=False, sinonimo__isnull=True)
                    | models.Q(concepto__isnull=True, sinonimo__isnull=False)
                ),
                name="embedding_exactly_one_owner",
            ),
            models.UniqueConstraint(
                fields=("concepto", "modelo"),
                condition=models.Q(concepto__isnull=False),
                name="embedding_concepto_modelo_unico",
            ),
            models.UniqueConstraint(
                fields=("sinonimo", "modelo"),
                condition=models.Q(sinonimo__isnull=False),
                name="embedding_sinonimo_modelo_unico",
            ),
        ]
        verbose_name = "vector de embedding"
        verbose_name_plural = "vectores de embeddings"

    def __str__(self):
        owner = self.concepto or self.sinonimo
        return f"{owner} ({self.modelo})"


class Relacion(models.Model):
    """A directed relationship versioned with the candidate ontology."""

    concepto_origen = models.ForeignKey(
        Concepto, on_delete=models.PROTECT, related_name="relaciones_origen"
    )
    concepto_destino = models.ForeignKey(
        Concepto, on_delete=models.PROTECT, related_name="relaciones_destino"
    )
    tipo = models.CharField(max_length=100)
    version = models.ForeignKey(
        VersionOntologia, on_delete=models.PROTECT, related_name="relaciones"
    )

    class Meta:
        verbose_name = "relación"
        verbose_name_plural = "relaciones"

    def __str__(self):
        return f"{self.concepto_origen} → {self.concepto_destino} ({self.tipo})"


class Propuesta(models.Model):
    """A proposed term and its aggregate recurrence indicators."""

    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        PRIORITARIA = "prioritaria", "Prioritaria"
        ACEPTADA = "aceptada", "Aceptada"
        FUSIONADA = "fusionada", "Fusionada"
        RECHAZADA = "rechazada", "Rechazada"

    termino = models.CharField(max_length=200)
    definicion_sugerida = models.TextField()
    evidencia = models.TextField()
    conceptos_cercanos = models.TextField()
    contador_apariciones = models.IntegerField(default=0)
    productos_distintos = models.IntegerField(default=0)
    estado = models.CharField(
        max_length=20, choices=Estado.choices, default=Estado.PENDIENTE
    )
    motivo = models.TextField(blank=True)

    class Meta:
        verbose_name = "propuesta"
        verbose_name_plural = "propuestas"

    def __str__(self):
        return self.termino


class AparicionPropuesta(models.Model):
    """Deduplicate product appearances without a cross-application FK."""

    propuesta = models.ForeignKey(
        Propuesta, on_delete=models.CASCADE, related_name="apariciones"
    )
    producto_id = models.PositiveBigIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("propuesta", "producto_id"),
                name="aparicion_propuesta_producto_unico",
            )
        ]
        verbose_name = "aparición de propuesta"
        verbose_name_plural = "apariciones de propuestas"

    def __str__(self):
        return f"{self.propuesta} en producto {self.producto_id}"


class Contradiccion(models.Model):
    """Two retained assertions awaiting an explicit human resolution."""

    class Estado(models.TextChoices):
        ABIERTA = "abierta", "Abierta"
        RESUELTA = "resuelta", "Resuelta"

    aseveracion_a_id = models.IntegerField()
    aseveracion_b_id = models.IntegerField()
    estado = models.CharField(
        max_length=20, choices=Estado.choices, default=Estado.ABIERTA
    )
    resolucion = models.TextField(blank=True)

    class Meta:
        verbose_name = "contradicción"
        verbose_name_plural = "contradicciones"

    def __str__(self):
        return (
            f"Contradicción entre aseveraciones "
            f"{self.aseveracion_a_id} y {self.aseveracion_b_id}"
        )


class PreguntaCompetencia(models.Model):
    """A competency question every candidate version must answer."""

    pregunta = models.TextField()
    respuesta_esperada = models.TextField()

    class Meta:
        verbose_name = "pregunta de competencia"
        verbose_name_plural = "preguntas de competencia"

    def __str__(self):
        return self.pregunta
