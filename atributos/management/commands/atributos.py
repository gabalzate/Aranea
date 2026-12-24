"""Generate candidate attributes for one product within a company tenant."""

from django.core.management.base import BaseCommand, CommandError

from cuentas.models import Empresa
from productos.models import Producto, Version

from ...models import Declaracion, Hipotesis
from ...pipeline import generar_atributos


class Command(BaseCommand):
    help = "Genera atributos y declaraciones con composición publicada."

    def add_arguments(self, parser):
        parser.add_argument("producto_id", type=int)
        parser.add_argument(
            "--empresa",
            required=True,
            metavar="NOMBRE_O_ID",
            help="Empresa propietaria del producto (nombre exacto o ID).",
        )

    def handle(self, *args, **options):
        empresa = self._empresa(options["empresa"])
        producto_id = options["producto_id"]
        producto = Producto.objects.filter(
            pk=producto_id, empresa=empresa
        ).first()
        if producto is None:
            raise CommandError(
                f"El producto {producto_id} no existe en la empresa "
                f"{empresa.nombre!r}."
            )

        version = (
            producto.versiones.filter(estado=Version.Estado.CONGELADA)
            .order_by("-numero", "-pk")
            .first()
            or producto.versiones.order_by("-numero", "-pk").first()
        )
        if version is None:
            raise CommandError(
                f"El producto {producto_id} no tiene una versión de fórmula."
            )

        try:
            revision = generar_atributos(version)
        except ValueError as exc:
            raise CommandError(str(exc)) from exc
        ejecucion = revision.ejecucion
        declaraciones = Declaracion.objects.filter(
            candidato__ejecucion=ejecucion
        ).count()
        hipotesis = Hipotesis.objects.filter(version=version).count()
        self.stdout.write(
            f"Ejecución {ejecucion.pk}: {ejecucion.estado}; "
            f"Candidatos: {ejecucion.atributos_candidatos.count()}; "
            f"Declaraciones: {declaraciones}; "
            f"Hipótesis: {hipotesis}; "
            f"Aseveraciones: {ejecucion.aseveraciones.count()}; "
            f"Revisión: {revision.pk} ({revision.estado})"
        )

    @staticmethod
    def _empresa(value):
        value = str(value)
        lookup = {"pk": int(value)} if value.isdigit() else {"nombre": value}
        try:
            return Empresa.objects.get(**lookup)
        except Empresa.DoesNotExist as exc:
            raise CommandError(f"La empresa {value!r} no existe.") from exc
