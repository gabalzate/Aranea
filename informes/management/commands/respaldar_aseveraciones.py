"""Backfill supporting passages for existing bibliographic assertions."""

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q

from cuentas.models import Empresa
from informes.models import Aseveracion
from investigacion import resolver_pasaje


class Command(BaseCommand):
    help = "Incorpora pasajes de respaldo a aseveraciones bibliográficas fuera del piloto."

    def add_arguments(self, parser):
        parser.add_argument(
            "--empresa",
            metavar="ID_O_NOMBRE",
            help="Limita el respaldo a una empresa (ID o nombre exacto).",
        )

    def handle(self, *args, **options):
        aseveraciones = Aseveracion.objects.filter(
            fuente_pasaje="", ejecucion__piloto__isnull=True
        ).filter(
            ~Q(fuente_doi="") | ~Q(fuente_titulo="")
        )
        if options["empresa"] is not None:
            aseveraciones = aseveraciones.filter(
                empresa=self._empresa(options["empresa"])
            )

        respaldadas = 0
        sin_pasaje = 0
        for aseveracion in aseveraciones.order_by("pk").iterator():
            pasaje = resolver_pasaje(
                doi=aseveracion.fuente_doi or None,
                pmid=aseveracion.fuente_pmid or None,
                title=aseveracion.fuente_titulo or None,
            )
            if pasaje:
                aseveracion.fuente_pasaje = pasaje
                aseveracion.save(update_fields=["fuente_pasaje"])
                respaldadas += 1
            else:
                sin_pasaje += 1

        self.stdout.write(
            f"Aseveraciones respaldadas: {respaldadas}. "
            f"Aseveraciones aún sin pasaje: {sin_pasaje}."
        )

    @staticmethod
    def _empresa(value):
        value = str(value)
        lookup = {"pk": int(value)} if value.isdigit() else {"nombre": value}
        try:
            return Empresa.objects.get(**lookup)
        except Empresa.DoesNotExist as exc:
            raise CommandError(f"La empresa {value!r} no existe.") from exc
