"""Run a diagnosis for one product within an explicit company tenant."""

from django.core.management.base import BaseCommand, CommandError

from cuentas.models import Empresa
from informes.pipeline import ejecutar_diagnostico, solicitar_diagnostico
from productos.models import Producto, Version


class Command(BaseCommand):
    help = "Diagnose a product's draft (or latest) version for one company."

    def add_arguments(self, parser):
        parser.add_argument("producto_id", type=int)
        parser.add_argument(
            "--empresa",
            required=True,
            metavar="ID_OR_NAME",
            help="Company tenant that owns the product (ID or exact name).",
        )

    def handle(self, *args, **options):
        empresa = self._empresa(options["empresa"])
        producto_id = options["producto_id"]
        producto = Producto.objects.filter(
            pk=producto_id, empresa=empresa
        ).first()
        if producto is None:
            raise CommandError(
                f"Product {producto_id} does not exist in company "
                f"{empresa.nombre!r}."
            )

        version = (
            producto.versiones.filter(estado=Version.Estado.BORRADOR)
            .order_by("-numero", "-pk")
            .first()
            or producto.versiones.order_by("-numero", "-pk").first()
        )
        if version is None:
            raise CommandError(f"Product {producto_id} has no formula version.")

        try:
            ejecucion = solicitar_diagnostico(version)
        except ValueError as exc:
            raise CommandError(str(exc)) from exc
        revision = ejecutar_diagnostico(ejecucion)
        self.stdout.write(
            f"Execution {ejecucion.pk}: {ejecucion.estado}; "
            f"Assertions: {ejecucion.aseveraciones.count()}; "
            f"Revision: {revision.pk} ({revision.estado})"
        )

    @staticmethod
    def _empresa(value):
        value = str(value)
        lookup = {"pk": int(value)} if value.isdigit() else {"nombre": value}
        try:
            return Empresa.objects.get(**lookup)
        except Empresa.DoesNotExist as exc:
            raise CommandError(f"Company {value!r} does not exist.") from exc
