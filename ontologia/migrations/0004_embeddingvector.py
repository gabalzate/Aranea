from django.contrib.postgres.operations import CreateExtension
from django.db import migrations, models
import django.db.models.deletion
import ontologia.fields


class Migration(migrations.Migration):
    dependencies = [("ontologia", "0003_transformacioncompuesto_factor_retencion")]

    operations = [
        CreateExtension("vector"),
        migrations.CreateModel(
            name="EmbeddingVector",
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
                ("modelo", models.CharField(max_length=200)),
                ("embedding", ontologia.fields.VectorField(dimensions=4096)),
                (
                    "concepto",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="embeddings",
                        to="ontologia.concepto",
                    ),
                ),
                (
                    "sinonimo",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="embeddings",
                        to="ontologia.sinonimo",
                    ),
                ),
            ],
            options={
                "verbose_name": "vector de embedding",
                "verbose_name_plural": "vectores de embeddings",
            },
        ),
        migrations.AddConstraint(
            model_name="embeddingvector",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("concepto__isnull", False), ("sinonimo__isnull", True)
                )
                | models.Q(("concepto__isnull", True), ("sinonimo__isnull", False)),
                name="embedding_exactly_one_owner",
            ),
        ),
        migrations.AddConstraint(
            model_name="embeddingvector",
            constraint=models.UniqueConstraint(
                condition=models.Q(("concepto__isnull", False)),
                fields=("concepto", "modelo"),
                name="embedding_concepto_modelo_unico",
            ),
        ),
        migrations.AddConstraint(
            model_name="embeddingvector",
            constraint=models.UniqueConstraint(
                condition=models.Q(("sinonimo__isnull", False)),
                fields=("sinonimo", "modelo"),
                name="embedding_sinonimo_modelo_unico",
            ),
        ),
    ]
