"""Run the end-to-end acceptance flow without retaining scenario data."""

from datetime import date
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.test import Client
from django.urls import reverse

from atributos.models import AtributoCandidato
from atributos.pipeline import generar_atributos
from composicion.pipeline import calcular_composicion, generar_mejoras
from cribado.models import SolicitudCribado
from cuentas.models import Empresa
from decisiones.models import Decision
from decisiones.services import registrar_decision
from evidencia.models import FichaEvidencia
from informes.models import Aseveracion, EjecucionAnalisis, RevisionInforme
from informes.pipeline import ejecutar_diagnostico, solicitar_diagnostico
from investigacion import (
    EgressAction,
    EgressFilter,
    OutboundPayload,
    PrivateContext,
    RecipeItem,
    ResearchClaim,
    ResearchResult,
)
from ontologia.governance import certificar_version, guardar_concepto_borrador
from ontologia.models import Concepto, VersionOntologia
from productos.models import Ingrediente, Operacion, Producto, Version
from validacion.models import Laboratorio


CASES = (
    "Operación nueva sin cambios de código",
    "Recorrido completo sin cribado molecular",
    "Aislamiento entre empresas",
    "Fallo de investigación y reanudación",
    "Devolución por el revisor",
    "Invalidación posterior a la publicación",
    "Auditoría del filtro de salida",
)


def _require(condition, reason):
    if not condition:
        raise AssertionError(reason)


def _kefir_snapshot():
    """Capture the existing reference product and its dependent records."""
    products = Producto.objects.filter(nombre__iregex=r"k[eéa]fir").order_by("pk")
    product_ids = list(products.values_list("pk", flat=True))
    return {
        "productos": list(
            products.values("pk", "empresa_id", "nombre", "categoria", "objetivo")
        ),
        "versiones": list(
            Version.objects.filter(producto_id__in=product_ids)
            .order_by("pk")
            .values("pk", "producto_id", "numero", "estado")
        ),
        "aseveraciones": list(
            Aseveracion.objects.filter(ejecucion__version__producto_id__in=product_ids)
            .order_by("pk")
            .values("pk", "ejecucion_id", "texto", "certeza", "verificacion")
        ),
    }


class AcceptanceScenario:
    """Drive public services and views using deterministic local research."""

    def __init__(self, stdout):
        self.stdout = stdout
        self.results = []
        self.suffix = uuid4().hex[:10]
        self.research_questions = []
        self.concept = None
        self.diagnosis_revision = None
        self.ficha = None

    def run(self):
        self._setup()
        checks = (
            self._new_operation,
            self._full_flow,
            self._tenant_isolation,
            self._failure_and_resume,
            self._reviewer_return,
            self._post_publication_invalidation,
            self._egress_audit,
        )
        for (number, title), check in zip(enumerate(CASES, start=1), checks):
            self._run_case(number, title, check)
        return self.results

    def _setup(self):
        self.company = Empresa.objects.create(
            nombre=f"Empresa Aceptación {self.suffix}",
            categoria="Alimentos y bebidas",
        )
        self.other_company = Empresa.objects.create(
            nombre=f"Empresa Aislamiento {self.suffix}",
            categoria="Alimentos y bebidas",
        )
        user_model = get_user_model()
        self.owner = user_model.objects.create_user(
            username=f"aceptacion-{self.suffix}",
            password="acceptance-only",
            empresa=self.company,
        )
        self.outsider = user_model.objects.create_user(
            username=f"aislamiento-{self.suffix}",
            password="acceptance-only",
            empresa=self.other_company,
        )
        self.reviewer = user_model.objects.create_superuser(
            username=f"revisor-{self.suffix}",
            password="acceptance-only",
            empresa=self.company,
        )
        self.second_reviewer = user_model.objects.create_superuser(
            username=f"revisor-2-{self.suffix}",
            password="acceptance-only",
            empresa=self.company,
        )
        self.product = Producto.objects.create(
            nombre=f"Bebida Aceptación {self.suffix}",
            categoria="Bebida alimentaria",
            objetivo="Evaluar evidencia para un distribuidor",
            empresa=self.company,
        )
        self.version = Version.objects.create(
            numero=1,
            fecha=date.today(),
            producto=self.product,
            empresa=self.company,
        )
        for name, quantity in (("Avena", "60"), ("Panela", "40")):
            Ingrediente.objects.create(
                nombre=name,
                cantidad=quantity,
                unidad="%",
                version=self.version,
                empresa=self.company,
            )
        Operacion.objects.create(
            tipo="Mezclado",
            descripcion="Mezclar hasta obtener una matriz homogénea",
            orden=1,
            version=self.version,
            empresa=self.company,
        )
        self.reviewer_client = Client(HTTP_HOST="localhost")
        self.reviewer_client.force_login(self.reviewer)
        self.owner_client = Client(HTTP_HOST="localhost")
        self.owner_client.force_login(self.owner)

    def _run_case(self, number, title, check):
        try:
            # A failed case cannot leave partial setup for the following cases.
            with transaction.atomic():
                reason = check()
            passed = True
        except Exception as exc:  # The report must expose every case result.
            passed = False
            reason = f"{type(exc).__name__}: {exc}"
        reason = " ".join(str(reason).split())
        if len(reason) > 240:
            reason = reason[:237] + "..."
        self.results.append(passed)
        self.stdout.write(
            f"{number}. {title}: {'PASÓ' if passed else 'FALLÓ'} — {reason}"
        )

    def _diagnosis_research(self, question):
        self.research_questions.append(question)
        return ResearchResult(
            summary="Resumen científico controlado.",
            claims=[
                ResearchClaim(
                    text="La operación tiene efectos documentados en la matriz alimentaria."
                )
            ],
        )

    @staticmethod
    def _composition_research(_question):
        return "Se conserva la cantidad como una estimación bibliográfica acotada."

    @staticmethod
    def _improvement_research(_question):
        return [
            {
                "descripcion": "Ajustar el tiempo de mezclado",
                "beneficio_esperado": "Conservar mejor los componentes de interés",
                "riesgo": "Puede cambiar la textura",
                "como_comprobaria": "Comparar composición y textura entre lotes",
            }
        ]

    @staticmethod
    def _attribute_research(_question):
        return "¿Qué mecanismo general podría explicar el atributo candidato?"

    def _start_review(self, revision):
        response = self.reviewer_client.post(
            reverse("review_start", args=[revision.pk])
        )
        _require(response.status_code == 302, "no se pudo iniciar la revisión")
        revision.refresh_from_db()
        _require(
            revision.estado == RevisionInforme.Estado.EN_REVISION,
            "la revisión no quedó en revisión",
        )

    def _publish(self, revision):
        self._start_review(revision)
        response = self.reviewer_client.post(
            reverse("review_publish", args=[revision.pk])
        )
        _require(response.status_code == 302, "la publicación no respondió correctamente")
        revision.refresh_from_db()
        _require(
            revision.estado == RevisionInforme.Estado.PUBLICADA,
            "la revisión no quedó publicada",
        )
        _require(revision.revisor_id == self.reviewer.pk, "falta el revisor de auditoría")
        return revision

    def _new_operation(self):
        self.concept = guardar_concepto_borrador(
            nombre="Reposo controlado de aceptación",
            nombre_canonico_en="Controlled acceptance resting",
            tipo="operacion",
        )
        _require(
            self.concept.estado == Concepto.Estado.CANDIDATO,
            "la operación no quedó como borrador",
        )
        candidate_version = self.concept.version
        certificar_version(
            candidate_version,
            [self.reviewer, self.second_reviewer],
            lambda pregunta, _version: pregunta.respuesta_esperada,
        )
        self.concept.refresh_from_db()
        candidate_version.refresh_from_db()
        _require(
            self.concept.estado == Concepto.Estado.ACTIVO
            and candidate_version.estado == VersionOntologia.Estado.ACTIVA,
            "la versión de ontología no quedó certificada",
        )
        operation = Operacion.objects.create(
            tipo=self.concept.nombre,
            descripcion="Reposar la mezcla en condiciones controladas",
            orden=2,
            version=self.version,
            empresa=self.company,
        )
        execution = solicitar_diagnostico(self.version, origen="evaluacion")
        self.diagnosis_revision = ejecutar_diagnostico(
            execution, research=self._diagnosis_research
        )
        execution.refresh_from_db()
        _require(
            execution.estado == EjecucionAnalisis.Estado.COMPLETADA,
            "el diagnóstico no terminó con la operación nueva",
        )
        _require(
            execution.aseveraciones.filter(operacion=operation).exists(),
            "la operación certificada no produjo una aseveración",
        )
        _require(
            any(self.concept.nombre in question for question in self.research_questions),
            "la investigación controlada no recibió la operación nueva",
        )
        return "concepto certificado, usado como etapa y diagnosticado sin editar código"

    def _full_flow(self):
        _require(self.diagnosis_revision is not None, "falta el diagnóstico del caso anterior")
        self._publish(self.diagnosis_revision)
        composition = self._publish(
            calcular_composicion(
                self.version, research=self._composition_research
            )
        )
        self._publish(
            generar_mejoras(self.version, research=self._improvement_research)
        )
        attributes = self._publish(
            generar_atributos(self.version, research=self._attribute_research)
        )
        candidate = attributes.ejecucion.atributos_candidatos.filter(
            via_evidencia=AtributoCandidato.ViaEvidencia.COMPOSICION
        ).first()
        _require(candidate is not None, "no se generó un atributo composicional")
        laboratory = Laboratorio.objects.create(
            nombre=f"Laboratorio Aceptación {self.suffix}",
            alcance="Análisis bromatológico",
            metodos_acreditados="Método controlado de aceptación",
        )
        decision = registrar_decision(
            self.version,
            Decision.Tipo.ENSAYO,
            "Medir el lote antes de comunicar el contenido",
            atributo_candidato=candidate,
            laboratorio=laboratory,
            resultado="Ensayo solicitado",
        )
        _require(decision.muestra_id is not None, "la decisión no quedó registrada")
        _require(
            not SolicitudCribado.objects.filter(empresa=self.company).exists(),
            "el recorrido creó una solicitud de cribado molecular",
        )
        for execution_type in (
            EjecucionAnalisis.Tipo.DIAGNOSTICO,
            EjecucionAnalisis.Tipo.COMPOSICION,
            EjecucionAnalisis.Tipo.MEJORAS,
            EjecucionAnalisis.Tipo.ATRIBUTOS,
        ):
            _require(
                self.version.ejecuciones_analisis.filter(
                    tipo=execution_type,
                    estado=EjecucionAnalisis.Estado.COMPLETADA,
                ).exists(),
                f"falta una ejecución completada de {execution_type}",
            )
        _require(
            composition.ejecucion.resultados_composicion.exists(),
            "la composición no guardó resultados",
        )
        self.ficha = FichaEvidencia.objects.create(
            empresa=self.company,
            revision=attributes,
        )
        self.ficha.approve(self.reviewer)
        response = self.owner_client.get(
            reverse("ficha_evidencia_download", args=[self.ficha.pk])
        )
        _require(response.status_code == 200, "la ficha aprobada no se pudo descargar")
        _require(
            response["Content-Type"] == "application/pdf"
            and response.content.startswith(b"%PDF-"),
            "la descarga no produjo un PDF válido",
        )
        return "fórmula, diagnóstico, revisiones, composición, mejoras, atributos, decisión y PDF completos"

    def _tenant_isolation(self):
        _require(self.ficha is not None, "falta una ficha para comprobar el aislamiento")
        execution = self.diagnosis_revision.ejecucion
        assertion = execution.aseveraciones.first()
        _require(assertion is not None, "falta una aseveración privada")
        for model, record in (
            (Producto, self.product),
            (EjecucionAnalisis, execution),
            (Aseveracion, assertion),
            (FichaEvidencia, self.ficha),
        ):
            _require(
                not model.objects.for_user(self.outsider).filter(pk=record.pk).exists(),
                f"la segunda empresa puede leer {model.__name__} de la primera",
            )
        other_product = Producto.objects.create(
            nombre="Producto de la segunda empresa",
            categoria="Alimento",
            objetivo="Usar el concepto público certificado",
            empresa=self.other_company,
        )
        other_version = Version.objects.create(
            numero=1,
            fecha=date.today(),
            producto=other_product,
            empresa=self.other_company,
        )
        other_operation = Operacion.objects.create(
            tipo=self.concept.nombre,
            descripcion="Uso independiente del concepto certificado",
            orden=1,
            version=other_version,
            empresa=self.other_company,
        )
        _require(
            Operacion.objects.for_user(self.outsider)
            .filter(pk=other_operation.pk)
            .exists(),
            "la segunda empresa no pudo usar el concepto certificado",
        )
        _require(
            not Aseveracion.objects.for_user(self.outsider).exists(),
            "el uso del concepto recuperó aseveraciones privadas",
        )
        return "for_user oculta producto, ejecución, aseveración y ficha; el concepto sí es reutilizable"

    def _failure_and_resume(self):
        version = Version.objects.create(
            numero=2,
            fecha=date.today(),
            producto=self.product,
            empresa=self.company,
        )
        operations = [
            Operacion.objects.create(
                tipo=f"Operación reanudable {order}",
                descripcion="Etapa controlada de resiliencia",
                orden=order,
                version=version,
                empresa=self.company,
            )
            for order in (1, 2)
        ]
        execution = solicitar_diagnostico(version, origen="evaluacion")
        calls = 0

        def fail_on_second_operation(question):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise RuntimeError("fallo controlado de investigación")
            return self._diagnosis_research(question)

        try:
            ejecutar_diagnostico(execution, research=fail_on_second_operation)
        except RuntimeError as exc:
            _require("fallo controlado" in str(exc), "ocurrió otro fallo de investigación")
        else:
            _require(False, "el fallo controlado no se produjo")
        execution.refresh_from_db()
        _require(
            execution.estado == EjecucionAnalisis.Estado.FALLIDA,
            "la ejecución no quedó fallida",
        )
        _require(
            "fallo controlado de investigación" in execution.detalle_fallo,
            "la ejecución no conservó la causa del fallo",
        )
        _require(
            execution.aseveraciones.filter(operacion=operations[0]).count() == 1,
            "no quedó registrado el último paso válido",
        )
        try:
            revision = ejecutar_diagnostico(
                execution, research=self._diagnosis_research
            )
        except ValueError as exc:
            raise AssertionError(
                f"la ejecución quedó fallida con su causa, pero no pudo reanudarse: {exc}"
            ) from exc
        execution.refresh_from_db()
        _require(
            execution.estado == EjecucionAnalisis.Estado.COMPLETADA,
            "la reanudación no completó la ejecución",
        )
        _require(
            execution.aseveraciones.filter(operacion=operations[0]).count() == 1,
            "la reanudación repitió el último paso válido",
        )
        _require(
            execution.aseveraciones.filter(operacion=operations[1]).exists(),
            "la reanudación no completó el paso pendiente",
        )
        _require(revision.estado == RevisionInforme.Estado.EN_COLA, "falta la revisión reanudada")
        return "fallo y causa registrados; la segunda llamada conserva el paso válido y completa"

    def _reviewer_return(self):
        revision = calcular_composicion(
            self.version, research=self._composition_research
        )
        self._start_review(revision)
        motivo = "Falta precisión en los supuestos de composición"
        response = self.reviewer_client.post(
            reverse("review_return", args=[revision.pk]),
            {"motivo": motivo},
        )
        _require(response.status_code == 302, "la devolución no respondió correctamente")
        revision.refresh_from_db()
        _require(
            revision.estado == RevisionInforme.Estado.DEVUELTA,
            "la revisión no quedó devuelta",
        )
        _require(revision.motivo == motivo, "no quedó registrado el motivo")
        _require(
            not revision.ejecucion.revisiones.filter(
                estado=RevisionInforme.Estado.PUBLICADA
            ).exists(),
            "la revisión devuelta quedó publicada",
        )
        return "la revisión quedó devuelta con motivo y sin publicación"

    def _post_publication_invalidation(self):
        _require(self.ficha is not None, "falta una ficha aprobada")
        self.ficha.refresh_from_db()
        _require(
            self.ficha.estado == FichaEvidencia.Estado.APROBADA_VIGENTE,
            "la ficha no estaba aprobada y vigente",
        )
        self.ficha.suspend()
        response = self.owner_client.get(
            reverse("ficha_evidencia_download", args=[self.ficha.pk])
        )
        _require(response.status_code == 410, "la suspensión no bloqueó la descarga")
        _require(
            "suspendida" in response.content.decode("utf-8"),
            "el bloqueo no explica la suspensión",
        )
        return "la ficha suspendida responde 410 y ya no permite descargar el PDF"

    def _egress_audit(self):
        ingredients = list(self.version.ingredientes.order_by("pk"))
        operations = list(self.version.operaciones.order_by("orden", "pk"))
        recipe = [
            RecipeItem(
                ingredient=ingredient.nombre,
                quantity=f"{ingredient.cantidad} {ingredient.unidad}".strip(),
            )
            for ingredient in ingredients
        ]
        process = [
            " ".join(f"{operation.tipo} {operation.descripcion}".split())
            for operation in operations
        ]
        context = PrivateContext(
            company_names=[self.company.nombre],
            product_names=[self.product.nombre],
            recipe=recipe,
            process=process,
        )
        combined = EgressFilter(context).evaluate(
            OutboundPayload(
                task_id="aceptacion-directa",
                question=f"Comparar {self.company.nombre} y {self.product.nombre}",
                recipe=recipe,
                process=process,
            )
        )
        _require(
            combined.action == EgressAction.BLOCK,
            "no bloqueó conjuntamente identificadores, receta y proceso completos",
        )
        general = EgressFilter(context).evaluate(
            OutboundPayload(
                task_id="aceptacion-general",
                question="What general effects does controlled resting have in food matrices?",
            )
        )
        _require(
            general.action == EgressAction.ALLOW,
            "una pregunta científica general no fue permitida",
        )
        recipe_filter = EgressFilter(context)
        first_recipe = recipe_filter.evaluate(
            OutboundPayload(
                task_id="aceptacion-receta-acumulada",
                question="General retention question",
                recipe=recipe[:1],
            )
        )
        cumulative_recipe = recipe_filter.evaluate(
            OutboundPayload(
                task_id="aceptacion-receta-acumulada",
                question="Another general retention question",
                recipe=recipe[1:],
            )
        )
        _require(
            first_recipe.action in (EgressAction.ALLOW, EgressAction.REDACT)
            and cumulative_recipe.action == EgressAction.BLOCK,
            "dos llamadas permitieron reconstruir las proporciones completas",
        )
        process_filter = EgressFilter(context)
        first_process = process_filter.evaluate(
            OutboundPayload(
                task_id="aceptacion-proceso-acumulado",
                question="General process question",
                process=process[:1],
            )
        )
        cumulative_process = process_filter.evaluate(
            OutboundPayload(
                task_id="aceptacion-proceso-acumulado",
                question="Another general process question",
                process=process[1:],
            )
        )
        _require(
            first_process.action in (EgressAction.ALLOW, EgressAction.REDACT)
            and cumulative_process.action == EgressAction.BLOCK,
            "dos llamadas permitieron reconstruir la secuencia completa",
        )
        return "bloquea revelación directa y acumulada; permite la pregunta científica general"


class Command(BaseCommand):
    help = "Ejecuta la aceptación funcional y revierte todos sus datos."

    def handle(self, *args, **options):
        kefir_before = _kefir_snapshot()
        try:
            with transaction.atomic():
                scenario = AcceptanceScenario(self.stdout)
                results = scenario.run()
                transaction.set_rollback(True)
        except Exception as exc:
            raise CommandError(f"No se pudo completar la aceptación: {exc}") from exc

        passed = sum(results)
        self.stdout.write(f"Resultado: {passed}/{len(CASES)} casos pasaron.")
        if _kefir_snapshot() != kefir_before:
            raise CommandError("Los datos de referencia de kefir cambiaron.")
        self.stdout.write("Datos de desarrollo: sin cambios.")
