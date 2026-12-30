"""Salida y reanudación privadas del piloto. No interviene en el flujo anterior."""

from dataclasses import asdict, dataclass, fields
from functools import wraps
from itertools import pairwise
from decimal import Decimal

from investigacion.egress import EgressAction, EgressFilter, OutboundPayload
from investigacion.models import AcademicResult
from investigacion.research import ResearchClients, SearchClient
from productos.models import Operacion, Parametro, Version

from .models import EjecucionAnalisis, PilotSearch
from .pipeline import _private_context


# Solo fenómenos generales. Ni siquiera la unión de las consultas contiene
# pasos ordenados, nombres de ingredientes, proporciones o parámetros.
_TOPICS = {
    "fritura": ("acrylamide formation", "lipid uptake"),
    "calentamiento": ("thermal degradation", "acrylamide formation"),
    "heating": ("thermal degradation", "acrylamide formation"),
    "mezclado": ("food dispersion stability", "emulsion stability"),
    "fermentación": ("food acidification", "microbial metabolism"),
    "fermentacion": ("food acidification", "microbial metabolism"),
    "horneado": ("thermal degradation", "acrylamide formation"),
    "mezclado/recubrimiento": ("food dispersion stability", "emulsion stability"),
    "secado a baja temperatura": ("moisture diffusion", "water activity"),
    "hervido": ("vitamin retention", "nutrient leaching"),
    "enfriamiento": ("starch retrogradation", "microbial growth"),
    "cooling": ("starch retrogradation", "microbial growth"),
}


_CONNECTORS = frozenset("a al con de del el en la las los por para un una y".split())


class PilotBlocked(Exception):
    """No exponer el motivo, la entrada ni la excepción del proveedor."""


def _closed(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except Exception:
            pass
        # Fuera del except para no conservar la excepción original.
        raise PilotBlocked("Investigación no disponible.")

    return wrapped


@dataclass(frozen=True, kw_only=True)
class PilotScope:
    """El servicio autorizado aporta empresa_id; nunca se toma de la petición."""

    empresa_id: int
    version_id: int
    ejecucion_id: int
    operacion_id: int

    def _policy(self):
        for value in vars(self).values():
            if type(value) is not int or value <= 0:
                raise PilotBlocked
        op = Operacion.objects.select_related(
            "version__producto", "version__empresa"
        ).get(
            pk=self.operacion_id,
            empresa_id=self.empresa_id,
            version_id=self.version_id,
            version__empresa_id=self.empresa_id,
            version__producto__empresa_id=self.empresa_id,
            version__estado=Version.Estado.CONGELADA,
            version__ejecuciones_analisis__pk=self.ejecucion_id,
            version__ejecuciones_analisis__empresa_id=self.empresa_id,
            version__ejecuciones_analisis__tipo=EjecucionAnalisis.Tipo.DIAGNOSTICO,
            version__ejecuciones_analisis__estado=EjecucionAnalisis.Estado.EJECUTANDO,
        )
        topics = _TOPICS[op.tipo.strip().lower()]
        version = op.version
        if any(children.exclude(empresa_id=self.empresa_id).exists()
               for children in (version.ingredientes, version.operaciones)):
            raise PilotBlocked
        context = _private_context(version)
        # Detectar también ecos de campos privados en los metadatos devueltos.
        for item in context.recipe:
            context.brand_names.append(item.ingredient)
            if item.quantity != "quantity not recorded":
                amount, _, unit = item.quantity.partition(" ")
                normalized = format(Decimal(amount).normalize(), "f")
                context.brand_names.extend([
                    item.quantity, f"{normalized} {unit}", f"{normalized}{unit}",
                ])
        # Una respuesta puede repetir solo parte de una descripción privada.
        private_text = [version.producto.objetivo, version.empresa.categoria,
                        version.cambios, *version.operaciones.values_list("descripcion", flat=True)]
        for text in filter(None, private_text):
            context.brand_names.append(text)
            context.brand_names.extend(
                " ".join(pair) for pair in pairwise(text.casefold().split())
                if not _CONNECTORS.issuperset(pair)
            )
        for param in Parametro.objects.filter(operacion__version=version):
            if param.empresa_id != self.empresa_id:
                raise PilotBlocked
            context.brand_names.append(param.nombre)
            # Una cifra sin unidad, por sí sola, no identifica una condición.
            if param.valor and (param.unidad.strip() or not param.valor.strip().isdecimal()):
                context.brand_names.extend([f"{param.valor} {param.unidad}",
                                            f"{param.valor}{param.unidad}"])
        egress = EgressFilter(context)
        for topic in topics:
            decision = egress.evaluate(OutboundPayload(task_id="pilot", question=topic))
            if decision.action != EgressAction.ALLOW:
                raise PilotBlocked
        return topics, egress

    @_closed
    def topics(self) -> tuple[str, ...]:
        return self._policy()[0]

    @_closed
    def check_public(self, topics: tuple[str, ...], texts: list[str]) -> None:
        current, egress = self._policy()
        if current != topics or egress.evaluate(OutboundPayload(
            task_id="pilot", terms=texts,
        )).action != EgressAction.ALLOW:
            raise PilotBlocked

    def guard(self, clients: ResearchClients) -> ResearchClients:
        return ResearchClients(**{
            field.name: _GuardedSearch(self, field.name, getattr(clients, field.name))
            for field in fields(ResearchClients)
        })


@dataclass(frozen=True, repr=False)
class _GuardedSearch:
    scope: PilotScope
    source: str
    provider: SearchClient

    @_closed
    def search(self, query: str, limit: int = 5) -> list[AcademicResult]:
        topics = self.scope.topics()
        if type(query) is not str or query not in topics:
            raise PilotBlocked
        if type(limit) is not int or not 1 <= limit <= 100:
            raise PilotBlocked
        topic = topics[topics.index(query)]
        key = dict(asdict(self.scope), source=self.source, topic=topic, limit=limit)
        saved = PilotSearch.objects.filter(**key).first()
        if saved is None:
            results = self.provider.search(topic, limit)
        else:
            results = [AcademicResult.model_validate(item) for item in saved.results]

        # Revalidar tras la espera y antes de reutilizar o guardar resultados.
        current, egress = self.scope._policy()
        if topic not in current:
            raise PilotBlocked
        public = []
        for result in results:
            if type(result) is not AcademicResult:
                raise PilotBlocked
            row = result.model_dump(mode="json", exclude={"supporting_passage"})
            values = [value for value in row.values() if isinstance(value, str)]
            decision = egress.evaluate(OutboundPayload(
                task_id="pilot", terms=values + result.authors,
            ))
            if decision.action != EgressAction.ALLOW:
                raise PilotBlocked
            public.append(row)
        if saved is None and public:
            PilotSearch.objects.get_or_create(**key, defaults={"results": public})
        return results
