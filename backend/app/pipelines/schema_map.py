"""Header resolution: map a file's column names onto a dataset's canonical columns.

Official files reach us in several header styles: DLD portal exports use field keys
(TRANS_VALUE) or display labels ("Amount"); Dubai Pulse / Dubai Data files use
snake_case (actual_worth). Each canonical column lists every known alias, and the
match is case- and punctuation-insensitive. Unknown columns are reported, never
guessed."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from app.pipelines.framework import SchemaError
from app.pipelines.normalize import area_key


@dataclass(frozen=True)
class ColumnSpec:
    name: str
    aliases: tuple[str, ...]
    required: bool = False


@dataclass(frozen=True)
class Resolution:
    mapping: dict[str, str]  # file header -> canonical name
    missing_optional: list[str]
    unknown: list[str]
    variant: str


def _key(header: str) -> str:
    return (area_key(header) or "").replace(" ", "")


def resolve_headers(
    headers: Sequence[str], specs: Sequence[ColumnSpec], variants: Mapping[str, set[str]]
) -> Resolution:
    by_alias: dict[str, str] = {}
    for spec in specs:
        for alias in (spec.name, *spec.aliases):
            by_alias.setdefault(_key(alias), spec.name)
    mapping: dict[str, str] = {}
    unknown: list[str] = []
    for h in headers:
        canonical = by_alias.get(_key(h))
        if canonical and canonical not in mapping.values():
            mapping[h] = canonical
        else:
            unknown.append(h)
    found = set(mapping.values())
    missing_required = [s.name for s in specs if s.required and s.name not in found]
    if missing_required:
        raise SchemaError(
            "The file is missing required columns: "
            + ", ".join(missing_required)
            + ". Found columns: "
            + ", ".join(headers[:40])
        )
    keys = {_key(h) for h in headers}
    variant = max(variants, key=lambda v: len(keys & {_key(a) for a in variants[v]})) if variants else "unknown"
    # A column counts as missing only if the detected layout normally has it: Dubai Data's
    # files have columns the portal export lacks, and the other way round.
    in_layout = {_key(a) for a in variants[variant]} if variants else None
    missing = [
        s.name
        for s in specs
        if not s.required
        and s.name not in found
        and (in_layout is None or any(_key(a) in in_layout for a in (s.name, *s.aliases)))
    ]
    return Resolution(mapping=mapping, missing_optional=missing, unknown=unknown, variant=variant)
