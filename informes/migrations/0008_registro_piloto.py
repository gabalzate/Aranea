from django.conf import settings
from django.db import migrations, models


def _registro():
    return [
        ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
        ('fecha', models.DateTimeField(auto_now_add=True)),
        ('empresa', models.ForeignKey(on_delete=models.PROTECT, to='cuentas.empresa')),
    ]


class Migration(migrations.Migration):
    dependencies = [('informes', '0007_pilotsearch'), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]

    operations = [
        migrations.CreateModel(
            name='Piloto',
            fields=_registro() + [
                ('version', models.ForeignKey(on_delete=models.PROTECT, to='productos.version')),
                ('ejecucion', models.OneToOneField(on_delete=models.PROTECT, related_name='piloto', to='informes.ejecucionanalisis')),
            ],
        ),
        migrations.CreateModel(
            name='OperacionPiloto',
            fields=_registro() + [
                ('atomos', models.JSONField(blank=True)),
                ('operacion', models.ForeignKey(on_delete=models.PROTECT, to='productos.operacion')),
                ('piloto', models.ForeignKey(on_delete=models.PROTECT, related_name='operaciones', to='informes.piloto')),
            ],
            options={'constraints': [models.UniqueConstraint(
                fields=('piloto', 'operacion'), name='operacion_piloto_unica',
            )]},
        ),
        migrations.CreateModel(
            name='DictamenPiloto',
            fields=_registro() + [
                ('estado', models.CharField(choices=[('pendiente', 'Pendiente'), ('aprobada', 'Aprobada'), ('excluida', 'Excluida')], max_length=12)),
                ('texto', models.TextField()),
                ('motivo', models.TextField()),
                ('aseveracion', models.ForeignKey(on_delete=models.PROTECT, related_name='dictamenes', to='informes.aseveracion')),
                ('revision', models.ForeignKey(on_delete=models.PROTECT, related_name='dictamenes', to='informes.revisioninforme')),
                ('revisor', models.ForeignKey(on_delete=models.PROTECT, to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.CreateModel(
            name='PublicacionPiloto',
            fields=_registro() + [
                ('numero', models.PositiveIntegerField()),
                ('snapshot', models.JSONField()),
                ('piloto', models.ForeignKey(on_delete=models.PROTECT, related_name='publicaciones', to='informes.piloto')),
                ('revision', models.OneToOneField(on_delete=models.PROTECT, related_name='publicacion', to='informes.revisioninforme')),
            ],
            options={'constraints': [models.UniqueConstraint(
                fields=('piloto', 'numero'), name='publicacion_piloto_unica',
            )]},
        ),
    ]
