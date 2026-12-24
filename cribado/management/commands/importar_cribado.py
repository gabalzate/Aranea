"""Import one external molecular screening result file."""

from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from cribado.models import SolicitudCribado
from cribado.services import importar_resultados


class Command(BaseCommand):
    help = "Importa resultados CSV o JSON para una solicitud de cribado."

    def add_arguments(self, parser):
        parser.add_argument("solicitud_id", type=int)
        parser.add_argument("archivo")

    def handle(self, *args, **options):
        try:
            solicitud = SolicitudCribado.objects.get(pk=options["solicitud_id"])
        except SolicitudCribado.DoesNotExist as exc:
            raise CommandError(
                f"No existe la solicitud de cribado #{options['solicitud_id']}."
            ) from exc
        try:
            data = Path(options["archivo"]).read_bytes()
        except OSError as exc:
            raise CommandError(f"No se pudo leer el archivo: {exc}") from exc
        try:
            created = importar_resultados(solicitud, data)
        except ValueError as exc:
            raise CommandError(str(exc)) from exc
        label = "par nuevo" if created == 1 else "pares nuevos"
        self.stdout.write(f"Resultados importados: {created} {label}.")
