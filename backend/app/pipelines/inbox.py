"""The import inbox: drop downloaded files into data/inbox/ and ingest them in one step.

Each file's dataset is recognised from its headers. Files that do not clearly match a
known layout are left in place with a note, never guessed. The known layouts are the
DLD portal's exports, and Dubai Data's files as shown in their public data previews.

Dubai Data splits a large register into zero-padded numbered parts
(transactions_..._0001.csv.gz, transactions_..._0002.csv.gz). Parts that share a name are
imported together as one dataset version, so duplicates and outliers are judged across
all of them. A group whose parts do not run 1..N (one still downloading, say) waits.
"""

from __future__ import annotations

import json
import re
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from app.core.config import get_settings
from app.pipelines.framework import SchemaError
from app.pipelines.readers import EXCEL_SUFFIXES, open_table, read_header
from app.pipelines.run import dataset_module, ingest_files, layout_variant
from app.pipelines.schema_map import _key, resolve_headers

# Datasets the inbox can recognise, and the source to record when a layout does not say.
SOURCE_FOR_DATASET = {
    "sales": "dld_sales",
    "rents": "dld_rents",
    "valuations": "dld_valuations",
    "projects": "dld_projects",
    "areas": "dubai_data_dld",
    "sale_index": "dubai_data_dld",
    "dubai_cpi": "ddse_cpi",
}
MIN_MATCHED_COLUMNS = 4
# Zero-padded part numbers only (name_0001), so a year such as sales_2026 is not mistaken for a part.
_PART = re.compile(r"^(?P<base>.+?)[_-](?P<part>0\d{2,3})$")
_SUFFIXES = (".gz", ".csv", ".txt", *EXCEL_SUFFIXES)


@dataclass(frozen=True)
class Detection:
    dataset: str | None
    scores: dict[str, int]
    reason: str
    variant: str | None = None


def is_table_file(path: Path) -> bool:
    name = path.name.lower()
    if name.endswith(".json.gz"):  # Dubai Data also offers JSON; the CSV is the format imported here
        return False
    return path.is_file() and (name.endswith((".csv", ".gz")) or path.suffix.lower() in EXCEL_SUFFIXES)


def base_name(path: Path) -> str:
    """The file name without its extensions (data.csv.gz -> data)."""
    name = path.name
    while True:
        lower = name.lower()
        cut = next((s for s in _SUFFIXES if lower.endswith(s)), None)
        if not cut:
            return name
        name = name[: -len(cut)]


def group_parts(paths: list[Path]) -> list[list[Path]]:
    """Group numbered parts of one file (name_0001, name_0002 ...) in part order; others stay
    alone. Whether a group is complete is checked by part_problem()."""
    groups: dict[str, list[tuple[int, Path]]] = {}
    singles: list[list[Path]] = []
    for path in sorted(paths):
        m = _PART.match(base_name(path))
        if m:
            groups.setdefault(m["base"].lower(), []).append((int(m["part"]), path))
        else:
            singles.append([path])
    grouped = [[p for _, p in sorted(items)] for items in groups.values()]
    return sorted(grouped + singles, key=lambda g: g[0].name)


def part_problem(group: list[Path]) -> str | None:
    """Parts must run 1, 2, ... N with none missing or repeated; otherwise wait for the download."""
    numbers = []
    for path in group:
        m = _PART.match(base_name(path))
        if not m:
            return None
        numbers.append(int(m["part"]))
    if sorted(numbers) != list(range(1, len(numbers) + 1)):
        return (
            f"Numbered parts {sorted(numbers)} are not a complete run from 1: a part is missing, repeated or still "
            "downloading. Put every part in the inbox, then run the import again."
        )
    return None


def read_headers(path: Path) -> list[str]:
    return read_header(open_table(path))


def detect_dataset(headers: list[str]) -> Detection:
    keys = {_key(h) for h in headers}
    scores: dict[str, int] = {}
    complete: dict[str, bool] = {}
    for name in SOURCE_FOR_DATASET:
        mod = dataset_module(name)
        scores[name] = len(keys & {_key(a) for c in mod.COLUMNS for a in (c.name, *c.aliases)})
        try:
            resolve_headers(headers, mod.COLUMNS, mod.VARIANTS)
            complete[name] = True
        except SchemaError:
            complete[name] = False
    ranked = sorted(scores, key=scores.get, reverse=True)
    best, runner_up = ranked[0], ranked[1]
    required = sum(1 for c in dataset_module(best).COLUMNS if c.required)
    if scores[best] < min(MIN_MATCHED_COLUMNS, required + 1):
        return Detection(None, scores, "Too few recognised columns for any known file layout.")
    if scores[best] == scores[runner_up]:
        return Detection(None, scores, f"Ambiguous: matches {best} and {runner_up} equally.")
    if not complete[best]:
        return Detection(None, scores, f"Looks like {best}, but required columns are missing.")
    variant = layout_variant(dataset_module(best), headers)
    return Detection(best, scores, f"Recognised as {best} ({variant} layout).", variant)


def source_for(dataset: str, variant: str | None) -> str:
    return getattr(dataset_module(dataset), "VARIANT_SOURCES", {}).get(variant or "") or SOURCE_FOR_DATASET[dataset]


@dataclass(frozen=True)
class InboxResult:
    file: str
    dataset: str | None
    status: str  # succeeded | failed | skipped
    message: str
    report: str | None = None


def ingest_inbox(data_dir: Path | None = None, progress: Callable[[int, int], None] | None = None) -> list[InboxResult]:
    data_dir = Path(data_dir or get_settings().data_dir)
    inbox = data_dir / "inbox"
    done = inbox / "done"
    inbox.mkdir(parents=True, exist_ok=True)
    results: list[InboxResult] = []
    for group in group_parts([p for p in inbox.iterdir() if is_table_file(p)]):
        label = ", ".join(p.name for p in group)
        problem = part_problem(group)
        if problem:
            _note(group, problem)
            results.append(InboxResult(label, None, "skipped", problem))
            continue
        try:
            headers = read_headers(group[0])
        except Exception as exc:  # a damaged file must not stop the other imports
            _note(group, f"Could not read the file: {type(exc).__name__}: {exc}")
            results.append(InboxResult(label, None, "skipped", f"Could not read the file: {exc}"))
            continue
        det = detect_dataset(headers)
        if det.dataset is None:
            _note(group, f"{det.reason}\nColumn matches per dataset: {det.scores}\nHeaders found: {', '.join(headers)}")
            results.append(InboxResult(label, None, "skipped", det.reason))
            continue
        parts = f" Imported together as parts 1 to {len(group)} of one file." if len(group) > 1 else ""
        # The inbox cannot know when a file was downloaded; its modification time is the closest record.
        modified = datetime.fromtimestamp(min(p.stat().st_mtime for p in group), UTC)
        try:
            manifest = ingest_files(
                det.dataset,
                group,
                source_key=source_for(det.dataset, det.variant),
                retrieval_method="manual",
                retrieved_at=modified,
                notes=f"Imported from the inbox. {det.reason}{parts} Retrieval time = the file's modification time.",
                data_dir=data_dir,
                progress=progress,
            )
        except ValueError as exc:  # refused before anything was recorded (same file twice, wrong layout)
            _note(group, str(exc))
            results.append(InboxResult(label, det.dataset, "failed", str(exc)))
            continue
        if manifest["status"] == "succeeded":
            done.mkdir(exist_ok=True)
            for path in group:
                shutil.move(str(path), done / path.name)
            message = det.reason
        else:
            errors = [i["message"] for i in _issues(manifest) if i["severity"] == "error"]
            message = errors[0] if errors else "The import failed; see the validation report."
            _note(group, f"{message}\nReport: {manifest['outputs']['report']}")
        results.append(InboxResult(label, det.dataset, manifest["status"], message, manifest["outputs"]["report"]))
    return results


def _note(group: list[Path], text: str) -> None:
    for path in group:
        path.with_name(path.name + ".not-imported.txt").write_text(text + "\n", encoding="utf-8")


def _issues(manifest: dict) -> list[dict]:
    return json.loads(Path(manifest["outputs"]["manifest"]).read_text(encoding="utf-8"))["report"]["issues"]
