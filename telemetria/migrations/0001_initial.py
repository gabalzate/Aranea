import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("cuentas", "0002_alter_usuario_managers"),
    ]

    operations = [
        migrations.CreateModel(
            name="HitoUso",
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
                (
                    "tipo",
                    models.CharField(
                        choices=[
                            ("primera_vista_revision", "Primera vista de revisión"),
                            ("primera_decision", "Primera decisión"),
                            ("primera_descarga_ficha", "Primera descarga de ficha"),
                        ],
                        max_length=32,
                    ),
                ),
                ("referencia_id", models.PositiveBigIntegerField()),
                ("fecha", models.DateTimeField(auto_now_add=True)),
                (
                    "origen",
                    models.CharField(
                        choices=[
                            ("cliente", "Cliente"),
                            ("evaluacion", "Evaluación"),
                            ("demo", "Demostración"),
                        ],
                        default="cliente",
                        max_length=20,
                    ),
                ),
                (
                    "empresa",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="hitos_uso",
                        to="cuentas.empresa",
                    ),
                ),
            ],
            options={
                "verbose_name": "hito de uso",
                "verbose_name_plural": "hitos de uso",
                "constraints": [
                    models.UniqueConstraint(
                        fields=("empresa", "tipo", "referencia_id"),
                        name="hito_uso_unico_por_referencia",
                    )
                ],
            },
        ),
    ]
