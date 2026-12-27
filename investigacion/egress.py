"""Deterministic de-identification boundary for outbound inference payloads."""

from collections import Counter
from decimal import Decimal
from enum import Enum
import re

from pydantic import BaseModel, Field


class RecipeItem(BaseModel):
    """An ingredient name and its quantity or proportion.

    Outbound items may omit the ingredient. Quantities alone are sufficient for
    the full-formula check, so removing names cannot bypass it.
    """

    ingredient: str = ""
    quantity: str = Field(min_length=1)


class PrivateContext(BaseModel):
    """Client-confidential identifiers, formula and process kept on the server."""

    company_names: list[str] = Field(default_factory=list)
    brand_names: list[str] = Field(default_factory=list)
    product_names: list[str] = Field(default_factory=list)
    supplier_names: list[str] = Field(default_factory=list)
    recipe: list[RecipeItem] = Field(default_factory=list)
    process: list[str] = Field(default_factory=list)


class OutboundPayload(BaseModel):
    """A proposed bounded question and its structured private disclosures.

    Callers must populate ``recipe`` and ``process`` when those disclosures are
    part of the proposal. ``requires_private_context`` marks a question that
    cannot be answered as a bounded, general scientific question.
    """

    task_id: str = Field(min_length=1)
    question: str = ""
    terms: list[str] = Field(default_factory=list)
    recipe: list[RecipeItem] = Field(default_factory=list)
    process: list[str] = Field(default_factory=list)
    requires_private_context: bool = False


class EgressAction(str, Enum):
    ALLOW = "allow"
    REDACT = "redact"
    BLOCK = "block"
    ESCALATE_INTERNAL_REVIEW = "escalar_revision_interna"


class EgressDecision(BaseModel):
    """The only payload that may leave is the one attached to allow/redact."""

    action: EgressAction
    payload: OutboundPayload | None = None
    removed_identifiers: list[str] = Field(default_factory=list)
    reason: str


def _normalize(text: str) -> str:
    return " ".join(text.casefold().split())


def _meaningful(text: str) -> bool:
    return any(character.isalnum() for character in text)


_QUANTITY_PATTERN = re.compile(
    r"^(?P<number>[+-]?(?:\d+(?:[.,]\d+)?|[.,]\d+))\s*(?P<unit>.*)$"
)
_UNIT_ALIASES = {
    alias: canonical
    for canonical, aliases in {
        "%": ("%", "percent", "per cent", "por ciento", "porcentaje"),
        "g": ("g", "gram", "grams", "gramo", "gramos"),
        "kg": ("kg", "kilogram", "kilograms", "kilogramo", "kilogramos"),
        "mg": ("mg", "milligram", "milligrams", "miligramo", "miligramos"),
        "ml": (
            "ml",
            "milliliter",
            "milliliters",
            "millilitre",
            "millilitres",
            "mililitro",
            "mililitros",
        ),
        "l": ("l", "liter", "liters", "litre", "litres", "litro", "litros"),
        "h": ("h", "hr", "hrs", "hour", "hours", "hora", "horas"),
        "min": ("min", "minute", "minutes", "minuto", "minutos"),
        "s": ("s", "second", "seconds", "segundo", "segundos"),
    }.items()
    for alias in aliases
}


def _canonical_quantity(quantity: str) -> tuple[str, ...]:
    """Return a numeric value and normalized unit, or normalized free text."""

    normalized = _normalize(quantity)
    match = _QUANTITY_PATTERN.fullmatch(normalized)
    if match is None:
        return ("text", normalized)
    number = Decimal(match.group("number").replace(",", "."))
    canonical_number = "0" if number == 0 else format(number, "f")
    if "." in canonical_number:
        canonical_number = canonical_number.rstrip("0").rstrip(".")
    unit = _normalize(match.group("unit"))
    canonical_unit = _UNIT_ALIASES.get(unit, unit)
    return ("quantity", canonical_number, canonical_unit)


def _covers_recipe(candidate: list[RecipeItem], private: list[RecipeItem]) -> bool:
    """Return whether candidate contains every private proportion.

    A counter deliberately ignores ingredient names and ordering. Extra items
    do not make disclosure of the complete private formula acceptable.
    """

    if not private:
        return False
    required = Counter(_canonical_quantity(item.quantity) for item in private)
    disclosed = Counter(_canonical_quantity(item.quantity) for item in candidate)
    return all(disclosed[quantity] >= count for quantity, count in required.items())


def _step_tokens(step: str) -> tuple[str, ...]:
    return tuple(_normalize(step).split())


def _tokens_contain(sequence: tuple[str, ...], part: tuple[str, ...]) -> bool:
    return bool(part) and any(
        sequence[start : start + len(part)] == part
        for start in range(len(sequence) - len(part) + 1)
    )


def _steps_overlap(first: tuple[str, ...], second: tuple[str, ...]) -> bool:
    if not first or not second:
        return first == second
    return _tokens_contain(first, second) or _tokens_contain(second, first)


def _contains_ordered_process(candidate: list[str], private: list[str]) -> bool:
    if not private:
        return False
    wanted = [_step_tokens(step) for step in private]
    proposed = [_step_tokens(step) for step in candidate]
    size = len(wanted)
    return any(
        all(
            _steps_overlap(proposed_step, wanted_step)
            for proposed_step, wanted_step in zip(
                proposed[start : start + size], wanted
            )
        )
        for start in range(len(proposed) - size + 1)
    )


def _covers_process(candidate: list[str], private: list[str]) -> bool:
    """Match disclosed steps one-to-one to ordered private step positions."""

    if not private:
        return False
    wanted = [_step_tokens(step) for step in private]
    proposed = [_step_tokens(step) for step in candidate]
    assigned: dict[int, int] = {}

    def assign(private_index: int, seen: set[int]) -> bool:
        for candidate_index, proposed_step in enumerate(proposed):
            if candidate_index in seen or not _steps_overlap(
                proposed_step, wanted[private_index]
            ):
                continue
            seen.add(candidate_index)
            if candidate_index not in assigned or assign(
                assigned[candidate_index], seen
            ):
                assigned[candidate_index] = private_index
                return True
        return False

    return all(assign(private_index, set()) for private_index in range(len(wanted)))


class EgressFilter:
    """Apply the §3.10 rules and track disclosures independently per task.

    Only allowed or redacted payloads update the tracker. A blocked proposal is
    not recorded as disclosed, and ``reset`` can clear one task or all tasks.
    """

    def __init__(self, context: PrivateContext) -> None:
        self.context = context
        self._recipe_by_task: dict[str, list[RecipeItem]] = {}
        self._process_by_task: dict[str, list[str]] = {}
        names = {
            name.strip()
            for name in (
                context.company_names
                + context.brand_names
                + context.product_names
                + context.supplier_names
            )
            if name.strip()
        }
        self._identifier_patterns = [
            (name, self._identifier_pattern(name))
            for name in sorted(names, key=len, reverse=True)
        ]

    @staticmethod
    def _identifier_pattern(name: str) -> re.Pattern[str]:
        words = [re.escape(word) for word in name.split()]
        return re.compile(
            r"(?<!\w)" + r"\s+".join(words) + r"(?!\w)",
            flags=re.IGNORECASE,
        )

    def _redact_text(self, text: str, removed: list[str]) -> str:
        cleaned = text
        for name, pattern in self._identifier_patterns:
            cleaned, replacements = pattern.subn("", cleaned)
            if replacements and name not in removed:
                removed.append(name)
        cleaned = re.sub(r"\(\s*\)|\[\s*\]|\{\s*\}", "", cleaned)
        cleaned = re.sub(r"\s+([,.;:!?])", r"\1", cleaned)
        return re.sub(r"\s+", " ", cleaned).strip(" -–—,;:")

    def _redact(
        self, payload: OutboundPayload
    ) -> tuple[OutboundPayload, list[str]]:
        removed: list[str] = []
        question = self._redact_text(payload.question, removed)
        terms = [
            cleaned
            for term in payload.terms
            if _meaningful(cleaned := self._redact_text(term, removed))
        ]
        recipe = []
        for item in payload.recipe:
            cleaned = RecipeItem(
                ingredient=self._redact_text(item.ingredient, removed),
                quantity=self._redact_text(item.quantity, removed),
            )
            if _meaningful(cleaned.ingredient) or _meaningful(cleaned.quantity):
                recipe.append(cleaned)
        process = [
            cleaned
            for step in payload.process
            if _meaningful(cleaned := self._redact_text(step, removed))
        ]
        if not _meaningful(question):
            question = ""
        return (
            payload.model_copy(
                update={
                    "question": question,
                    "terms": terms,
                    "recipe": recipe,
                    "process": process,
                },
                deep=True,
            ),
            removed,
        )

    @staticmethod
    def _has_scientific_content(payload: OutboundPayload) -> bool:
        return bool(
            _meaningful(payload.question)
            or payload.terms
            or payload.recipe
            or payload.process
        )

    def evaluate(self, payload: OutboundPayload) -> EgressDecision:
        """Apply direct-disclosure, escalation, redaction, then cumulative rules."""

        if _covers_recipe(payload.recipe, self.context.recipe):
            return self._block("Full recipe proportions must remain private.")
        if _contains_ordered_process(payload.process, self.context.process):
            return self._block("The full ordered process must remain private.")
        if payload.requires_private_context:
            return EgressDecision(
                action=EgressAction.ESCALATE_INTERNAL_REVIEW,
                reason="Answering requires private context; internal review is required.",
            )

        cleaned, removed = self._redact(payload)
        if not self._has_scientific_content(cleaned):
            return EgressDecision(
                action=EgressAction.BLOCK,
                removed_identifiers=removed,
                reason="No general scientific content remains after de-identification.",
            )
        if _covers_recipe(cleaned.recipe, self.context.recipe):
            return self._block("Full recipe proportions must remain private.", removed)
        if _contains_ordered_process(cleaned.process, self.context.process):
            return self._block("The full ordered process must remain private.", removed)

        recipe_so_far = self._recipe_by_task.get(payload.task_id, [])
        process_so_far = self._process_by_task.get(payload.task_id, [])
        if _covers_recipe(recipe_so_far + cleaned.recipe, self.context.recipe):
            return self._block(
                "Cumulative disclosures would reconstruct the full recipe.", removed
            )
        if _covers_process(process_so_far + cleaned.process, self.context.process):
            return self._block(
                "Cumulative disclosures would reconstruct the full process.", removed
            )

        self._recipe_by_task.setdefault(payload.task_id, []).extend(
            item.model_copy(deep=True) for item in cleaned.recipe
        )
        self._process_by_task.setdefault(payload.task_id, []).extend(cleaned.process)
        return EgressDecision(
            action=EgressAction.REDACT if removed else EgressAction.ALLOW,
            payload=cleaned,
            removed_identifiers=removed,
            reason=(
                "Private identifiers were removed from the scientific payload."
                if removed
                else "Payload is limited to de-identified scientific content."
            ),
        )

    @staticmethod
    def _block(reason: str, removed: list[str] | None = None) -> EgressDecision:
        return EgressDecision(
            action=EgressAction.BLOCK,
            removed_identifiers=removed or [],
            reason=reason,
        )

    def reset(self, task_id: str | None = None) -> None:
        """Clear cumulative disclosures for one task, or for every task."""

        if task_id is None:
            self._recipe_by_task.clear()
            self._process_by_task.clear()
            return
        self._recipe_by_task.pop(task_id, None)
        self._process_by_task.pop(task_id, None)
