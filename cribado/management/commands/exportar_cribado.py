"""Export one molecular screening package to a local ZIP file."""

from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from cribado.models import SolicitudCribado
from cribado.services import exportar_paquete


class Command(BaseCommand):
    help = "Exporta el paquete ZIP de una solicitud de cribado."

    def add_arguments(self, parser):
        parser.add_argument("solicitud_id", type=int)
        parser.add_argument(
            "destino",
            nargs="?",
            help="Ruta del ZIP; por defecto, <package_id>.zip.",
        )

    def handle(self, *args, **options):
        try:
            solicitud = SolicitudCribado.objects.get(pk=options["solicitud_id"])
        except SolicitudCribado.DoesNotExist as exc:
            raise CommandError(
                f"No existe la solicitud de cribado #{options['solicitud_id']}."
            ) from exc
        destination = Path(options["destino"] or f"{solicitud.package_id}.zip")
        try:
            archive = exportar_paquete(solicitud)
            destination.write_bytes(archive)
        except (ValueError, OSError) as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(f"Paquete exportado: {destination}")
