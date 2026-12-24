"""Register an investment decision for one product within a company tenant."""

from django.core.management.base import BaseCommand, CommandError

from cuentas.models import Empresa
from productos.models import Producto, Version
from validacion.models import Laboratorio

from ...models import Decision
from ...services import registrar_decision


class Command(BaseCommand):
    help = "Registra una decisión de inversión para una versión de producto."

    def add_arguments(self, parser):
        parser.add_argument("producto_id", type=int)
        parser.add_argument(
            "--empresa",
            required=True,
            metavar="NOMBRE_O_ID",
            help="Empresa propietaria del producto (nombre exacto o ID).",
        )
        parser.add_argument(
            "--tipo",
            required=True,
            choices=Decision.Tipo.values,
            help="Tipo de decisión: cribado, ensayo o no_invertir.",
        )
        parser.add_argument(
            "--regla",
            required=True,
            help="Regla de rango que aplica el dueño del producto.",
        )
        parser.add_argument(
            "--resultado",
            default="",
            help="Resultado opcional de la decisión.",
        )
        parser.add_argument(
            "--laboratorio",
            metavar="NOMBRE_O_ID",
            help="Laboratorio del ensayo (nombre exacto o ID).",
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

        laboratorio = self._laboratorio(options["laboratorio"])
        try:
            decision = registrar_decision(
                version,
                options["tipo"],
                options["regla"],
                laboratorio=laboratorio,
                resultado=options["resultado"],
            )
        except ValueError as exc:
            raise CommandError(str(exc)) from exc

        cribado = decision.solicitud_cribado
        muestra = decision.muestra
        self.stdout.write(
            f"Decisión {decision.pk}: {decision.tipo}; "
            f"Regla de rango: {decision.regla_rango}; "
            + (
                f"Solicitud de cribado: {cribado.pk} ({cribado.package_id}); "
                if cribado
                else "Sin solicitud de cribado; "
            )
            + (
                f"Muestra: {muestra.pk} ({muestra.lote})"
                if muestra
                else "Sin muestra"
            )
        )

    @staticmethod
    def _empresa(value):
        value = str(value)
        lookup = {"pk": int(value)} if value.isdigit() else {"nombre": value}
        try:
            return Empresa.objects.get(**lookup)
        except Empresa.DoesNotExist as exc:
            raise CommandError(f"La empresa {value!r} no existe.") from exc

    @staticmethod
    def _laboratorio(value):
        if value is None:
            return None
        value = str(value)
        lookup = {"pk": int(value)} if value.isdigit() else {"nombre": value}
        try:
            return Laboratorio.objects.get(**lookup)
        except Laboratorio.DoesNotExist as exc:
            raise CommandError(f"El laboratorio {value!r} no existe.") from exc
