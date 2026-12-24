from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("ontologia", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="VersionOntologia",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("numero", models.IntegerField(unique=True)),
                ("fecha", models.DateTimeField(auto_now_add=True)),
                (
                    "estado",
                    models.CharField(
                        choices=[
                            ("candidata", "Candidata"),
                            ("activa", "Activa"),
                            ("retirada", "Retirada"),
                        ],
                        default="candidata",
                        max_length=20,
                    ),
                ),
                ("cambios", models.TextField()),
                (
                    "revisores",
                    models.ManyToManyField(
                        blank=True,
                        related_name="versiones_ontologia_revisadas",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "versión de ontología",
                "verbose_name_plural": "versiones de ontología",
                "ordering": ("numero",),
            },
        ),
        migrations.CreateModel(
            name="Concepto",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("nombre", models.CharField(max_length=200)),
                ("nombre_canonico_en", models.CharField(blank=True, max_length=200)),
                ("tipo", models.CharField(max_length=100)),
                (
                    "estado",
                    models.CharField(
                        choices=[
                            ("candidato", "Candidato"),
                            ("activo", "Activo"),
                            ("retirado", "Retirado"),
                        ],
                        default="candidato",
                        max_length=20,
                    ),
                ),
                (
                    "chebi_id",
                    models.CharField(
                        blank=True, max_length=50, verbose_name="identificador ChEBI"
                    ),
                ),
                (
                    "foodon_id",
                    models.CharField(
                        blank=True, max_length=50, verbose_name="identificador FoodOn"
                    ),
                ),
                (
                    "po2_id",
                    models.CharField(
                        blank=True, max_length=50, verbose_name="identificador PO2"
                    ),
                ),
                (
                    "uniprot_id",
                    models.CharField(
                        blank=True, max_length=50, verbose_name="identificador UniProt"
                    ),
                ),
                (
                    "pdb_id",
                    models.CharField(
                        blank=True, max_length=20, verbose_name="identificador PDB"
                    ),
                ),
                (
                    "padre",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="hijos",
                        to="ontologia.concepto",
                    ),
                ),
                (
                    "version",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="conceptos",
                        to="ontologia.versionontologia",
                    ),
                ),
            ],
            options={
                "verbose_name": "concepto",
                "verbose_name_plural": "conceptos",
            },
        ),
        migrations.CreateModel(
            name="Propuesta",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("termino", models.CharField(max_length=200)),
                ("definicion_sugerida", models.TextField()),
                ("evidencia", models.TextField()),
                ("conceptos_cercanos", models.TextField()),
                ("contador_apariciones", models.IntegerField(default=0)),
                ("productos_distintos", models.IntegerField(default=0)),
                (
                    "estado",
                    models.CharField(
                        choices=[
                            ("pendiente", "Pendiente"),
                            ("prioritaria", "Prioritaria"),
                            ("aceptada", "Aceptada"),
                            ("fusionada", "Fusionada"),
                            ("rechazada", "Rechazada"),
                        ],
                        default="pendiente",
                        max_length=20,
                    ),
                ),
                ("motivo", models.TextField(blank=True)),
            ],
            options={
                "verbose_name": "propuesta",
                "verbose_name_plural": "propuestas",
            },
        ),
        migrations.CreateModel(
            name="Contradiccion",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("aseveracion_a_id", models.IntegerField()),
                ("aseveracion_b_id", models.IntegerField()),
                (
                    "estado",
                    models.CharField(
                        choices=[("abierta", "Abierta"), ("resuelta", "Resuelta")],
                        default="abierta",
                        max_length=20,
                    ),
                ),
                ("resolucion", models.TextField(blank=True)),
            ],
            options={
                "verbose_name": "contradicción",
                "verbose_name_plural": "contradicciones",
            },
        ),
        migrations.CreateModel(
            name="PreguntaCompetencia",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("pregunta", models.TextField()),
                ("respuesta_esperada", models.TextField()),
            ],
            options={
                "verbose_name": "pregunta de competencia",
                "verbose_name_plural": "preguntas de competencia",
            },
        ),
        migrations.CreateModel(
            name="AparicionPropuesta",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("producto_id", models.PositiveBigIntegerField()),
                (
                    "propuesta",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="apariciones",
                        to="ontologia.propuesta",
                    ),
                ),
            ],
            options={
                "verbose_name": "aparición de propuesta",
                "verbose_name_plural": "apariciones de propuestas",
            },
        ),
        migrations.CreateModel(
            name="Sinonimo",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("termino", models.CharField(max_length=200)),
                ("idioma", models.CharField(default="es", max_length=10)),
                (
                    "concepto",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="sinonimos",
                        to="ontologia.concepto",
                    ),
                ),
            ],
            options={
                "verbose_name": "sinónimo",
                "verbose_name_plural": "sinónimos",
            },
        ),
        migrations.CreateModel(
            name="Relacion",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("tipo", models.CharField(max_length=100)),
                (
                    "concepto_destino",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="relaciones_destino",
                        to="ontologia.concepto",
                    ),
                ),
                (
                    "concepto_origen",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="relaciones_origen",
                        to="ontologia.concepto",
                    ),
                ),
                (
                    "version",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="relaciones",
                        to="ontologia.versionontologia",
                    ),
                ),
            ],
            options={
                "verbose_name": "relación",
                "verbose_name_plural": "relaciones",
            },
        ),
        migrations.AddConstraint(
            model_name="aparicionpropuesta",
            constraint=models.UniqueConstraint(
                fields=("propuesta", "producto_id"),
                name="aparicion_propuesta_producto_unico",
            ),
        ),
    ]
