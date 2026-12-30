from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('informes', '0008_registro_piloto')]
    operations = [
        migrations.CreateModel(
            name='MedicionPiloto',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('fecha', models.DateTimeField(auto_now_add=True)),
                ('empresa', models.ForeignKey(on_delete=models.PROTECT, to='cuentas.empresa')),
                ('piloto', models.ForeignKey(on_delete=models.PROTECT, related_name='mediciones', to='informes.piloto')),
                ('operacion', models.ForeignKey(on_delete=models.PROTECT, to='productos.operacion')),
                ('intento', models.PositiveIntegerField()),
                ('etapa', models.CharField(max_length=16)),
                ('tokens_entrada', models.PositiveBigIntegerField(null=True)),
                ('tokens_salida', models.PositiveBigIntegerField(null=True)),
                ('tokens_totales', models.PositiveBigIntegerField(null=True)),
                ('costo_cop', models.DecimalField(max_digits=14, decimal_places=2, null=True)),
                ('duracion_ms', models.PositiveBigIntegerField()),
                ('parcial', models.BooleanField()),
                ('fallo', models.BooleanField()),
            ],
            options={'constraints': [models.UniqueConstraint(
                fields=('piloto', 'intento', 'operacion', 'etapa'), name='medicion_piloto_unica',
            )]},
        ),
    ]
