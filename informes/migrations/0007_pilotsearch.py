from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("informes", "0006_fuenteaseveracion")]

    operations = [
        migrations.CreateModel(
            name="PilotSearch",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("source", models.CharField(max_length=32)),
                ("topic", models.CharField(max_length=100)),
                ("limit", models.PositiveSmallIntegerField()),
                ("results", models.JSONField()),
                ("empresa", models.ForeignKey(on_delete=models.CASCADE, to="cuentas.empresa")),
                ("version", models.ForeignKey(on_delete=models.CASCADE, to="productos.version")),
                ("ejecucion", models.ForeignKey(on_delete=models.CASCADE, to="informes.ejecucionanalisis")),
                ("operacion", models.ForeignKey(on_delete=models.CASCADE, to="productos.operacion")),
            ],
            options={
                "constraints": [models.UniqueConstraint(
                    fields=("empresa", "version", "ejecucion", "operacion", "source", "topic", "limit"),
                    name="unique_pilot_search",
                )],
            },
        ),
    ]
