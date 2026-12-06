"""Orchestrates one ingestion: register the raw file(s), validate and clean them, then
write the cleaned dataset with its manifest and validation report.

One dataset version can span several files: Dubai Data splits a large register into
numbered parts (..._0001.csv.gz, ..._0002.csv.gz) that must be cleaned together, so
duplicates and outlier statistics are judged across all of them.

Loading into PostgreSQL will be a separate step (a loader is planned, not yet written),
so files can be validated before a database is available."""

from __future__ import annotations

import hashlib
import importlib
import re
import zipfile
import zlib
from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path
from types import ModuleType
from typing import Any

import pandas as pd

from app.core.config import get_settings
from app.pipelines.engine import run_chunked
from app.pipelines.files import RawFile, register_raw_file, sha256_of
from app.pipelines.framework import RunReport, SchemaError, profile_frame, profile_parquet, write_outputs
from app.pipelines.readers import DEFAULT_CHUNK_ROWS, iter_chunks, open_table, read_all, read_header
from app.pipelines.schema_map import _key
from app.pipelines.sources import SOURCES, dataset_page

DATASET_MODULES = {
    "sales": "app.pipelines.datasets.sales",
    "rents": "app.pipelines.datasets.rents",
    "valuations": "app.pipelines.datasets.valuations",
    "projects": "app.pipelines.datasets.projects",
    "areas": "app.pipelines.datasets.areas",
    "sale_index": "app.pipelines.datasets.sale_index",
    "dubai_cpi": "app.pipelines.datasets.dubai_cpi",
    "worldbank": "app.pipelines.datasets.worldbank",
    "buildings": "app.pipelines.datasets.buildings",
    "building_parts": "app.pipelines.datasets.buildings",
}


def dataset_module(name: str) -> ModuleType:
    if name not in DATASET_MODULES:
        raise ValueError(f"Unknown dataset '{name}'. Known: {', '.join(sorted(DATASET_MODULES))}")
    return importlib.import_module(DATASET_MODULES[name])


TABULAR_DLD_DATASETS = ("sales", "rents", "valuations", "projects")


def _scores(headers: Sequence[str], names: Sequence[str]) -> dict[str, int]:
    keys = {_key(h) for h in headers}
    out = {}
    for name in names:
        cols = dataset_module(name).COLUMNS
        out[name] = len(keys & {_key(a) for c in cols for a in (c.name, *c.aliases)})
    return out


def check_dataset_type(dataset: str, headers: list[str]) -> None:
    """Refuse a file whose headers match another DLD dataset better than the one
    chosen (for example a sales export uploaded as valuations: they share labels
    such as 'Area' and 'Amount', so required columns alone cannot tell them apart)."""
    if dataset not in TABULAR_DLD_DATASETS:
        return
    scores = _scores(headers, TABULAR_DLD_DATASETS)
    best = max(scores, key=scores.get)
    if best != dataset and scores[best] > scores[dataset]:
        raise SchemaError(
            f"This file looks like a DLD {best} export ({scores[best]} matching columns) rather than {dataset} "
            f"({scores[dataset]} matching columns). Import it as {best}."
        )


def layout_variant(mod: ModuleType, headers: Sequence[str]) -> str | None:
    variants = getattr(mod, "VARIANTS", None)
    if not variants:
        return None
    keys = {_key(h) for h in headers}
    return max(variants, key=lambda v: len(keys & {_key(a) for a in variants[v]}))


def check_source(mod: ModuleType, headers: Sequence[str], source_key: str, report: RunReport) -> None:
    """Provenance must say where a file really came from: warn when the column layout
    belongs to a different source than the one given."""
    expected = getattr(mod, "VARIANT_SOURCES", {}).get(layout_variant(mod, headers) or "")
    if expected and expected != source_key:
        report.issue(
            "warning",
            "source_does_not_match_layout",
            f"The columns are in the layout published by {SOURCES[expected].name} ({expected}), but the file was "
            f"imported as {source_key}. Check the recorded source before loading this version.",
            1,
        )


def read_table(path: Path) -> tuple[pd.DataFrame, str]:
    """Read a whole file as text columns (kept for callers that need a frame)."""
    table = open_table(path)
    return read_all(table), table.description


def ingest_file(dataset: str, path: Path, **kwargs: Any) -> dict[str, Any]:
    return ingest_files(dataset, [path], **kwargs)


def _version_digest(raws: list[RawFile]) -> str:
    if len(raws) == 1:
        return raws[0].sha256
    return hashlib.sha256("".join(sorted(r.sha256 for r in raws)).encode()).hexdigest()


_TRAILING_NUMBER = re.compile(r"(\d+)(?=\D*$)")


def _part_order(path: Path) -> tuple[str, int]:
    """Numbered parts in numeric order (name_2 before name_10), whatever order they were given in."""
    m = _TRAILING_NUMBER.search(path.name)
    return (path.name[: m.start()].lower(), int(m.group(1))) if m else (path.name.lower(), -1)


# A damaged or incomplete file (an interrupted download, a broken workbook) raises one of these.
_DAMAGED = (EOFError, OSError, zlib.error, zipfile.BadZipFile, ImportError)


def _precheck(mod: ModuleType, dataset: str, paths: list[Path], source_key: str) -> Exception | None:
    """Checks made before anything is registered, so a wrong source or licence is never recorded:
    the same file twice, parts whose columns differ, the wrong dataset, a layout from another
    source. Raises ValueError for those. A file that cannot be read at all is returned, so the
    run still registers what was received and fails with a report."""
    digests = [sha256_of(p) for p in paths]
    if len(set(digests)) < len(digests):
        same = [p.name for p, d in zip(paths, digests, strict=True) if digests.count(d) > 1]
        raise ValueError(f"The same file was given more than once ({', '.join(same)}); each part must be different.")
    if getattr(mod, "read", None):
        return None
    try:
        headers = [read_header(open_table(p)) for p in paths]
    except (ValueError, *_DAMAGED) as exc:
        return exc
    for other, h in zip(paths[1:], headers[1:], strict=True):
        if h != headers[0]:
            raise ValueError(
                f"{other.name} does not have the same columns as {paths[0].name}, so they are not parts of one dataset."
            )
    check_dataset_type(dataset, headers[0])
    expected = getattr(mod, "VARIANT_SOURCES", {}).get(layout_variant(mod, headers[0]) or "")
    if expected and expected != source_key:
        raise ValueError(
            f"The columns are in the layout published by {SOURCES[expected].name} ({expected}), not {source_key}. "
            f"Import the file with the source {expected}, so its provenance and licence are recorded correctly."
        )
    return None


def ingest_files(
    dataset: str,
    paths: Sequence[Path],
    *,
    source_key: str,
    retrieval_method: str = "manual",
    source_url: str | None = None,
    retrieved_at: datetime | None = None,
    notes: str | None = None,
    data_dir: Path | None = None,
    chunk_rows: int = DEFAULT_CHUNK_ROWS,
    progress: Callable[[int, int], None] | None = None,
) -> dict[str, Any]:
    if source_key not in SOURCES:
        raise ValueError(f"Unknown source '{source_key}'. Known: {', '.join(sorted(SOURCES))}")
    if not paths:
        raise ValueError("No files given.")
    source = SOURCES[source_key]
    mod = dataset_module(dataset)
    data_dir = Path(data_dir or get_settings().data_dir)
    paths = sorted((Path(p) for p in paths), key=_part_order)
    try:
        unreadable = _precheck(mod, dataset, paths, source_key)
    except SchemaError as exc:  # the wrong dataset: refused before anything is recorded
        raise ValueError(str(exc)) from exc
    raws = [
        register_raw_file(
            p,
            source_key=source_key,
            dataset=dataset,
            retrieval_method=retrieval_method,
            retrieved_at=retrieved_at,
            source_url=source_url or dataset_page(source_key, dataset),
            licence=source.licence_name,
            notes=notes,
            data_dir=data_dir,
        )
        for p in paths
    ]
    report = RunReport(dataset, source_key)
    version_label = f"{source_key}:{dataset}@{raws[0].retrieved_at[:10]}#{_version_digest(raws)[:12]}"
    manifest: dict[str, Any] = {
        "version_label": version_label,
        "source_key": source_key,
        "source_name": source.name,
        "publisher": source.publisher,
        "dataset": dataset,
        "transform_version": mod.VERSION,
        "raw_file": raws[0].to_dict(),
        "raw_files": [r.to_dict() for r in raws],
        "is_demo": False,
    }
    if not mod.PROFILE.get("dates"):
        manifest["reporting_period_note"] = "not applicable: the dataset has no date column"
    out_dir = data_dir / "processed" / dataset / source_key / version_label.split("@", 1)[1].replace("#", "_")
    clean: pd.DataFrame | None = None
    parquet: Path | None = None
    try:
        if unreadable is not None:
            raise unreadable
        reader = getattr(mod, "read", None)  # datasets with non-tabular raw files (e.g. API JSON) bring their own
        if reader:
            if len(raws) != 1:
                raise ValueError("This dataset is imported one file at a time.")
            frame, encoding = reader(data_dir / raws[0].stored_path)
            report.step("read_file", f"Read {len(frame):,} rows ({encoding}).", None, len(frame), encoding=encoding)
            clean = mod.transform(frame, report)
        else:
            tables = [open_table(data_dir / r.stored_path) for r in raws]
            files = f"{len(tables)} files" if len(tables) > 1 else "the file"
            kinds = sorted({t.description for t in tables})
            report.step(
                "read_file",
                f"Read {files} as text ({'; '.join(kinds)}).",
                None,
                None,
                encoding=tables[0].encoding or tables[0].kind,
                compression=tables[0].compression,
                files=[
                    {"name": r.original_filename, "encoding": t.encoding or t.kind, "compression": t.compression}
                    for r, t in zip(raws, tables, strict=True)
                ],
            )
            read_step = report.steps[-1]
            if hasattr(mod, "prepare"):
                chunks = ((i, chunk) for i, t in enumerate(tables) for chunk in iter_chunks(t, chunk_rows))
                result = run_chunked(
                    mod,
                    chunks,
                    report,
                    out_dir,
                    file_names=[r.original_filename for r in raws],
                    work_dir=data_dir / "tmp",
                    on_chunk=progress,
                )
                read_step.rows_out = result.rows_read
                read_step.params["chunk_rows"] = chunk_rows
                parquet = result.parquet
                report.profile = profile_parquet(parquet, **mod.PROFILE)
                stored = result.rows_written
            else:
                frames = [read_all(t) for t in tables]
                frame = frames[0] if len(frames) == 1 else pd.concat(frames, ignore_index=True)
                read_step.rows_out = len(frame)
                clean = mod.transform(frame, report)
        if clean is not None:
            report.profile = profile_frame(clean, **mod.PROFILE)
            stored = len(clean)
        date_cols = mod.PROFILE.get("dates") or [None]
        dates = report.profile.get("dates", {}).get(date_cols[0], {})
        manifest["reporting_period_start"] = dates.get("earliest")
        manifest["reporting_period_end"] = dates.get("latest")
        if stored == 0:
            report.issue("error", "no_rows_stored", "No row survived validation, so nothing can be loaded.", 1)
            report.finish("failed")
        else:
            report.finish("succeeded")
    except SchemaError as exc:
        _fail(report, "schema_mismatch", str(exc))
        clean, parquet = pd.DataFrame(), None
    except ValueError as exc:  # unreadable dates or encodings: fail loudly, never guess
        _fail(report, "unreadable_values", str(exc))
        clean, parquet = pd.DataFrame(), None
    except _DAMAGED as exc:
        _fail(
            report,
            "unreadable_file",
            f"The file could not be read to the end: it looks incomplete or damaged (an interrupted download?). "
            f"Download it again. Detail: {type(exc).__name__}: {exc}",
        )
        clean, parquet = pd.DataFrame(), None
    except Exception as exc:  # anything unexpected still leaves a failed report instead of a half-written run
        _fail(report, "run_error", f"The run stopped with an unexpected error: {type(exc).__name__}: {exc}")
        clean, parquet = pd.DataFrame(), None
    manifest["outputs"] = write_outputs(clean, report, manifest, out_dir, parquet=parquet)
    manifest["status"] = report.status
    return manifest


def _fail(report: RunReport, code: str, message: str) -> None:
    report.accumulate = False
    report.issue("error", code, message, 1)
    report.finish("failed")
