"""Attempt-local research measurements; never store the questions or answers."""

from collections.abc import Mapping
from dataclasses import replace
from decimal import Decimal
from time import monotonic_ns

from investigacion.config import get_settings

from .services import registrar_costo_intento

# Provisional COP rates, replaced by provider billing reconciliation.
COP_POR_TOKEN_ENTRADA = Decimal("0.01")
COP_POR_TOKEN_SALIDA = Decimal("0.03")


def _usages(result):
    checkpoints = getattr(result, "checkpoints", None)
    if checkpoints is not None:
        # Search and verification checkpoints are not model calls.
        return [
            step.token_usage for step in checkpoints
            if step.token_usage or getattr(step, "step", None) in ("plan", "sintesis")
        ]
    return [getattr(result, "_token_usage", None) or getattr(result, "token_usage", None)]


def _count(usage, key):
    value = usage.get(key) if isinstance(usage, Mapping) else None
    return value if type(value) is int and value >= 0 else None


def _add(current, value):
    return current if value is None else (current or 0) + value


class ConsumoIntento:
    def __init__(self, ejecucion):
        self.ejecucion = ejecucion
        self.elapsed_ns = None
        self.partial = False
        self.inputs = self.outputs = self.total = None
        self.total_only = 0

    def call(self, question, live, injected=None):
        kwargs = {}
        if injected is None:
            settings = get_settings()
            # Historical diagnoses without a snapshot keep their original default.
            model = self.ejecucion.modelo_investigacion or settings.nan_model
            kwargs["settings"] = replace(settings, nan_model=model)
        research = live if injected is None else injected
        start = monotonic_ns()
        try:
            result = research(question, **kwargs)
        except Exception:
            self.partial = True
            raise
        finally:
            self.elapsed_ns = _add(self.elapsed_ns, monotonic_ns() - start)
        for usage in _usages(result) or [None]:
            inputs = _count(usage, "input_tokens")
            outputs = _count(usage, "output_tokens")
            total = _count(usage, "total_tokens")
            if inputs is None or outputs is None:
                self.partial = True
            elif total is None:
                total = inputs + outputs
            if not inputs and not outputs and total:
                self.total_only += total
                self.partial = True
            self.inputs = _add(self.inputs, inputs)
            self.outputs = _add(self.outputs, outputs)
            self.total = _add(self.total, total)
        return result

    def record(self):
        cost = None
        if any(value is not None for value in (self.inputs, self.outputs, self.total)):
            cost = (
                ((self.inputs or 0) + self.total_only) * COP_POR_TOKEN_ENTRADA
                + (self.outputs or 0) * COP_POR_TOKEN_SALIDA
            ).quantize(Decimal("0.01"))
        registrar_costo_intento(
            self.ejecucion,
            intento=self.ejecucion.intentos,
            costo_api=cost,
            costo_compute=Decimal("0.00") if cost is not None else None,
            estimado=cost is not None,
            tokens_entrada=self.inputs,
            tokens_salida=self.outputs,
            tokens_totales=self.total,
            duracion_ms=None if self.elapsed_ns is None else self.elapsed_ns // 1_000_000,
            parcial=self.partial,
        )
