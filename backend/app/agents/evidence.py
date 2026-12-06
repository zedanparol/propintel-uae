"""Evidence: every figure an agent may mention, with its kind and provenance.

Agents never state a number they did not get from a tool. Each tool result becomes one or
more Evidence items with an id (E1, E2 ...); text cites them, and the validator removes any
sentence whose numbers are not in the evidence or in the user's own question.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Literal

Kind = Literal["record", "estimate", "calculated", "assumption", "interpretation"]
KIND_LABEL = {
    "record": "Official historical record",
    "estimate": "Machine-learning prediction",
    "calculated": "Financial or statistical calculation",
    "assumption": "Assumption (user-defined or default)",
    "interpretation": "AI-generated interpretation",
}


@dataclass
class Evidence:
    id: str
    kind: Kind
    label: str
    value: float | None
    unit: str
    source: str
    agent: str
    period: str | None = None
    sample_size: int | None = None
    dataset_version: str | None = None
    formula: str | None = None
    note: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)

    def display(self) -> str:
        return format_value(self.value, self.unit)


def format_value(value: float | None, unit: str) -> str:
    if value is None:
        return "not available"
    if unit == "%":
        return f"{value:.2f}%"
    if unit in ("AED", "AED/sqft", "AED/month"):
        return f"AED {value:,.0f}" + ("/sq ft" if unit == "AED/sqft" else "/month" if unit == "AED/month" else "")
    if unit == "count":
        return f"{value:,.0f}"
    if unit == "index":
        return f"{value:,.2f}"
    return f"{value:,.2f} {unit}".strip()


@dataclass
class Ledger:
    """The run's evidence, in the order it was collected."""

    items: list[Evidence] = field(default_factory=list)

    def add(self, agent: str, kind: Kind, label: str, value: float | None, unit: str, source: str, **extra) -> Evidence:
        e = Evidence(f"E{len(self.items) + 1}", kind, label, value, unit, source, agent, **extra)
        self.items.append(e)
        return e

    def by_id(self) -> dict[str, Evidence]:
        return {e.id: e for e in self.items}


_NUMBER = re.compile(r"(?<![\w.])-?\d[\d,]*(?:\.\d+)?")


def numbers_in(text: str) -> list[float]:
    out = []
    for m in _NUMBER.finditer(text):
        token = m.group(0).replace(",", "")
        try:
            out.append(float(token))
        except ValueError:
            continue
    return out


def grounded_values(ledger: Ledger, question: str) -> set[float]:
    """Every number a text may contain: evidence values in their displayed roundings, numbers
    the user wrote, sample sizes, years and periods, and evidence ids."""
    allowed: set[float] = set(numbers_in(question))
    for e in ledger.items:
        allowed.add(float(e.id[1:]))
        for text in (e.display(), e.period or "", e.label, e.note or "", e.formula or ""):
            allowed.update(numbers_in(text))
        if e.value is not None:
            for digits in (0, 1, 2):
                allowed.add(round(e.value, digits))
        if e.sample_size is not None:
            allowed.add(float(e.sample_size))
    return allowed


def ungrounded(text: str, allowed: set[float]) -> list[float]:
    """Numbers in `text` that no evidence or question supports (small counting words like 1-5 allowed)."""
    return [n for n in numbers_in(text) if n not in allowed and not (0 <= n <= 5 and float(n).is_integer())]
