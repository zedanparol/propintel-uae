"""Bounded-memory cleaning for large official files.

The full DLD registers on Dubai Data run to millions of rows (transactions arrive as
two gzip files of about 586 MB each), far more than fits in memory as text. Datasets
that can be that large are cleaned in two passes:

1. Each chunk of the file goes through the dataset's row-by-row cleaning (its
   `prepare` function) and is written to a temporary Parquet part.
2. Decisions that need every row (removing duplicates, outlier statistics per
   segment, numbering identical rows) are made from just the columns they need.
   The parts are then read back one at a time, the decisions applied, and the
   cleaned file written.

Peak memory is one chunk plus a few decision columns, not the whole file. A small
file is simply one chunk, so tests exercise exactly the same code.

A dataset module using this engine defines:
    prepare(chunk, report, ctx) -> DataFrame   row-level cleaning of one chunk. It keeps
                                               the chunk's row labels, and may add helper
                                               columns starting with "_" (for example
                                               "_flags": comma-separated outlier codes)
    decide(parts, report, ctx) -> Decisions    whole-file decisions (helpers below)
    OUTPUT_TYPES                                output column -> type name
    finish_part(part, report, ctx)  (optional) per-part counts once decisions are applied
"""

from __future__ import annotations

import os
import shutil
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from app.pipelines.framework import RunReport
from app.pipelines.normalize import robust_outliers_levels

ROW_SHIFT = 40  # _rid = (file number << 40) | row number within the file
OUTLIER_COLUMNS = ("is_outlier", "outlier_reasons")

_ARROW_TYPES: dict[str, pa.DataType] = {
    "string": pa.string(),
    "float": pa.float64(),
    "int16": pa.int16(),
    "int32": pa.int32(),
    "int64": pa.int64(),
    "bool": pa.bool_(),
    "datetime": pa.timestamp("us"),
    "list": pa.list_(pa.string()),
}
_PANDAS_TYPES = {
    "string": "string",
    "float": "float64",
    "int16": "Int16",
    "int32": "Int32",
    "int64": "Int64",
    "bool": "boolean",
    "datetime": "datetime64[us]",
}


def arrow_schema(output_types: dict[str, str]) -> pa.Schema:
    return pa.schema([(name, _ARROW_TYPES[kind]) for name, kind in output_types.items()])


def conform(df: pd.DataFrame, output_types: dict[str, str]) -> pd.DataFrame:
    """The output columns in order, each in its declared type (absent columns empty), so
    every part of a file, and every file of a dataset, has the same schema."""
    out = pd.DataFrame(index=df.index)
    for name, kind in output_types.items():
        if name not in df:
            out[name] = pd.Series([None] * len(df), index=df.index, dtype="object")
            out[name] = out[name] if kind == "list" else _cast(out[name], kind)
            continue
        col = df[name]
        out[name] = col.astype("object").where(col.notna(), None) if kind == "list" else _cast(col, kind)
    return out


def _cast(col: pd.Series, kind: str) -> pd.Series:
    if kind == "datetime":
        return pd.to_datetime(col).astype("datetime64[us]")
    if kind in ("float", "int16", "int32", "int64") and not pd.api.types.is_numeric_dtype(col):
        col = pd.to_numeric(col.astype("object").where(col.notna(), None), errors="coerce")
    if kind == "bool" and col.dtype == object:
        col = col.where(col.notna(), None)
    return col.astype(_PANDAS_TYPES[kind])


def row_hash(frame: pd.DataFrame) -> pd.Series:
    """A 64-bit hash of every value in each row (column order fixed by the caller)."""
    return pd.util.hash_pandas_object(frame, index=False).astype("uint64")


def make_rids(file_no: int, index: pd.Index) -> np.ndarray:
    return (np.int64(file_no) << np.int64(ROW_SHIFT)) | index.to_numpy(dtype="int64")


def append_reason(reasons: pd.Series, mask: pd.Series | np.ndarray, code: str) -> pd.Series:
    """Add an outlier reason code to the rows in `mask` ("a,b" text, missing when none)."""
    mask = np.asarray(mask, dtype=bool)
    if not mask.any():
        return reasons
    out = reasons.astype("object").copy()
    current = out[mask]
    out[mask] = [f"{r},{code}" if isinstance(r, str) else code for r in current]
    return out


@dataclass
class Decisions:
    """Whole-file outcomes, keyed by _rid: rows to drop, outlier codes to add, new ids."""

    drop: np.ndarray = field(default_factory=lambda: np.array([], dtype="int64"))
    reasons: dict[str, np.ndarray] = field(default_factory=dict)
    ids: pd.Series | None = None  # indexed by _rid: replaces source_record_id
    id_suffix: pd.Series | None = None  # indexed by _rid: appended to source_record_id


class Parts:
    """The temporary Parquet parts of one run, readable a few columns at a time."""

    def __init__(self, directory: Path, file_names: list[str]) -> None:
        self.directory = directory
        self.paths: list[Path] = []
        self.file_names = file_names

    def add(self, frame: pd.DataFrame) -> None:
        path = self.directory / f"part-{len(self.paths):05d}.parquet"
        frame.to_parquet(path, index=False)
        self.paths.append(path)

    def columns(
        self,
        names: Iterable[str],
        dictionary: Iterable[str] = (),
        where_true: str | None = None,
        ordered: bool = True,
    ) -> pd.DataFrame:
        """Selected columns from every part. Text columns named in `dictionary` are read as
        categories, which keeps millions of repeated area or type names small in memory.
        With `where_true`, only rows where that boolean column is true are read."""
        names = list(dict.fromkeys(["_rid", *names]))
        if not self.paths:
            return pd.DataFrame({n: pd.Series(dtype="object") for n in names})
        schema = pq.read_schema(self.paths[0])
        text = {f.name for f in schema if pa.types.is_string(f.type) or pa.types.is_large_string(f.type)}
        as_dict = [c for c in dictionary if c in text]
        filters = [(where_true, "==", True)] if where_true else None
        table = pq.read_table(self.paths, columns=names, read_dictionary=as_dict or None, filters=filters)
        # File order matters ("keep the first copy", "#1 before #2"), and _rid encodes it.
        return (table.sort_by("_rid") if ordered else table).to_pandas()

    def values(self, rids: np.ndarray, column: str) -> pd.Series:
        """One column's values for the given rows, indexed by _rid (read one part at a time)."""
        wanted = pd.Index(np.unique(rids))
        found = []
        for path in self.paths:
            frame = pd.read_parquet(path, columns=["_rid", column])
            hit = frame[frame["_rid"].isin(wanted)]
            if len(hit):
                found.append(hit)
        if not found:
            return pd.Series(dtype="object")
        both = pd.concat(found, ignore_index=True)
        return pd.Series(both[column].to_numpy(), index=both["_rid"].to_numpy())

    def sample(self, rids: np.ndarray, columns: list[str], n: int = 5) -> list[dict]:
        """A few example rows (file, row number as in a spreadsheet, and the named columns)."""
        wanted = list(dict.fromkeys(int(r) for r in rids[:n]))
        if not wanted:
            return []
        remaining = set(wanted)
        rows: dict[int, dict] = {}
        for path in self.paths:
            if not remaining:
                break
            frame = pd.read_parquet(path, columns=list(dict.fromkeys(["_rid", *columns])))
            for _, row in frame[frame["_rid"].isin(remaining)].iterrows():
                rid = int(row["_rid"])
                remaining.discard(rid)
                entry: dict[str, Any] = {"row": (rid & ((1 << ROW_SHIFT) - 1)) + 2}
                if len(self.file_names) > 1:
                    entry["file"] = self.file_names[rid >> ROW_SHIFT]
                entry.update({c: (None if pd.isna(row[c]) else str(row[c])) for c in columns})
                rows[rid] = entry
        return [rows[r] for r in wanted if r in rows]


@dataclass
class DedupeResult:
    drop: np.ndarray  # exact duplicates (every value equal): later copies are removed
    conflicts: np.ndarray  # same key, different values: kept, flagged and given an id suffix
    suffix: pd.Series  # _rid -> "#2", "#3" ... for the conflicting rows


def dedupe_decision(
    parts: Parts, key: str, report: RunReport, *, key_label: str, sample_columns: list[str]
) -> DedupeResult:
    """Exact duplicate rows (every cleaned value equal, compared by a 64-bit row hash): the
    first copy is kept and the later copies are removed, since they add nothing. Rows that
    share `key` but differ are all KEPT: the first under its id, later ones with "#2",
    "#3" ... appended and flagged "conflicting_duplicate", so they are excluded from
    statistics but stay available for review.

    Keys are compared as 64-bit hashes, read one part at a time, so millions of ids never
    sit in memory as text; rows whose key hashes match are then re-checked on the real
    key, so a hash collision cannot affect a row."""
    pieces = []
    for path in parts.paths:
        part = pd.read_parquet(path, columns=["_rid", key, "_hash"])
        pieces.append(
            pd.DataFrame(
                {
                    "_rid": part["_rid"].to_numpy(),
                    "_k": pd.util.hash_pandas_object(part[key], index=False).to_numpy(),
                    "_hash": part["_hash"].to_numpy(),
                }
            )
        )
    frame = (
        pd.concat(pieces, ignore_index=True).sort_values("_rid", kind="stable")
        if pieces
        else pd.DataFrame({"_rid": pd.Series(dtype="int64"), "_k": [], "_hash": []})
    )
    del pieces
    exact = frame.duplicated(subset=["_k", "_hash"], keep="first")
    remaining = frame.loc[~exact]
    shared = remaining.duplicated(subset=["_k"], keep=False)
    suspects = remaining.loc[shared, ["_rid"]]
    suffix = pd.Series(dtype="string")
    conflict_rids = np.array([], dtype="int64")
    if len(suspects):
        keys = parts.values(suspects["_rid"].to_numpy(), key)
        suspects = suspects.assign(_key=keys.reindex(suspects["_rid"]).to_numpy()).sort_values("_rid")
        occurrence = suspects.groupby("_key", sort=False, dropna=False).cumcount()
        later = occurrence > 0
        conflict_rids = suspects.loc[later, "_rid"].to_numpy("int64")
        suffix = pd.Series(("#" + (occurrence[later] + 1).astype("string")).to_numpy(), index=conflict_rids)
    exact_rids = frame.loc[exact, "_rid"].to_numpy(dtype="int64")
    shown = [key, *sample_columns]
    report.issue(
        "warning",
        "exact_duplicate",
        "Identical rows appeared more than once; one copy kept.",
        len(exact_rids),
        key,
        parts.sample(exact_rids, shown),
    )
    report.issue(
        "warning",
        "conflicting_duplicate",
        f"Different rows shared a {key_label}. All are kept: the first under its id, later ones with #2, #3 ... "
        "added to the id, flagged and excluded from statistics. Review these records.",
        len(conflict_rids),
        key,
        parts.sample(conflict_rids, shown),
    )
    report.add_count("duplicates_removed", len(exact_rids))
    report.add_count("conflicting_duplicates_flagged", len(conflict_rids))
    report.step(
        "deduplicate",
        f"Across the whole file: removed exact duplicate rows; kept rows that share a {key_label} but differ, "
        "numbered and flagged.",
        len(frame),
        len(frame) - len(exact_rids),
        exact=len(exact_rids),
        conflicting=len(conflict_rids),
    )
    return DedupeResult(exact_rids, conflict_rids, suffix)


def robust_decision(
    parts: Parts,
    *,
    value: str,
    levels: list[list[str]],
    eligible: str,
    exclude: np.ndarray,
    threshold: float,
    min_group_size: int,
    min_log_scale: float = 0.05,
) -> tuple[np.ndarray, np.ndarray]:
    """Rows whose `value` is more than `threshold` robust deviations from the median of their
    group (log scale), among rows marked `eligible` and not in `exclude`. `levels` lists the
    groupings from most to least specific; each row is judged within the first level whose
    group has at least `min_group_size` rows (normalize.robust_outliers_levels). Returns
    (flagged _rids, _rids that no level could judge)."""
    columns = list(dict.fromkeys(c for level in levels for c in level))
    frame = parts.columns([value, *columns], dictionary=columns, where_true=eligible, ordered=False)
    keep = frame[value].notna()
    if len(exclude):
        keep &= ~frame["_rid"].isin(exclude)
    if not keep.all():
        frame = frame[keep]
    if frame.empty:
        return np.array([], dtype="int64"), np.array([], dtype="int64")
    # Category codes group exactly like the values (missing is its own group) at a fraction of the memory.
    codes = {c: (frame[c].cat.codes if isinstance(frame[c].dtype, pd.CategoricalDtype) else frame[c]) for c in columns}
    groupings = [pd.DataFrame({c: codes[c] for c in level}, index=frame.index) for level in levels]
    flagged, not_judged = robust_outliers_levels(
        frame[value], groupings, threshold=threshold, min_group_size=min_group_size, min_log_scale=min_log_scale
    )
    return frame.loc[flagged, "_rid"].to_numpy(dtype="int64"), frame.loc[not_judged, "_rid"].to_numpy(dtype="int64")


@dataclass
class ChunkedResult:
    rows_read: int
    rows_written: int
    parquet: Path


def run_chunked(
    mod: Any,
    chunks: Iterable[tuple[int, pd.DataFrame]],
    report: RunReport,
    out_dir: Path,
    *,
    file_names: list[str],
    work_dir: Path,
    on_chunk: Callable[[int, int], None] | None = None,
) -> ChunkedResult:
    """Clean `chunks` (pairs of file number and text chunk) with a two-pass dataset module."""
    ctx: dict[str, Any] = {}
    tmp = work_dir / f"run-{uuid.uuid4().hex[:12]}"
    tmp.mkdir(parents=True, exist_ok=True)
    parts = Parts(tmp, file_names)
    out_dir.mkdir(parents=True, exist_ok=True)
    final = out_dir / "cleaned.parquet"
    body_types = {k: v for k, v in mod.OUTPUT_TYPES.items() if k not in OUTLIER_COLUMNS}
    helper_types: dict[str, str] = getattr(mod, "HELPER_TYPES", {})
    hashed = [c for c in body_types if c not in getattr(mod, "HASH_EXCLUDE", ())]
    rows_read = 0
    try:
        report.accumulate = True
        for file_no, chunk in chunks:
            rows_read += len(chunk)
            ctx["file_no"], ctx["file_name"] = file_no, file_names[file_no]
            before = {k: len(i.sample_rows) for k, i in report.issues.items()}
            prepared = mod.prepare(chunk, report, ctx)
            if len(file_names) > 1:  # say which part each new example row comes from
                for k, issue in report.issues.items():
                    for sample in issue.sample_rows[before.get(k, 0) :]:
                        sample.setdefault("file", file_names[file_no])
            body = conform(prepared, body_types)
            # Helper columns get one declared type in every part (an all-empty chunk must not
            # produce a different Parquet type, or the parts could not be read together).
            for col, kind in helper_types.items():
                body[col] = _cast(prepared[col], kind) if col in prepared else conform(prepared, {col: kind})[col]
            for col in prepared.columns:
                if col.startswith("_") and col not in helper_types:
                    body[col] = prepared[col]
            body["_rid"] = make_rids(file_no, body.index)
            body["_hash"] = row_hash(body[hashed])
            parts.add(body)
            if on_chunk:
                on_chunk(file_no, rows_read)
        report.accumulate = False

        decisions: Decisions = mod.decide(parts, report, ctx)
        schema = arrow_schema(mod.OUTPUT_TYPES)
        written = 0
        partial = final.with_name(final.name + ".partial")
        with pq.ParquetWriter(partial, schema) as writer:
            for path in parts.paths:
                part = pd.read_parquet(path)
                if len(decisions.drop):
                    part = part[~part["_rid"].isin(decisions.drop)]
                if decisions.ids is not None:
                    part["source_record_id"] = decisions.ids.reindex(part["_rid"]).to_numpy()
                if decisions.id_suffix is not None and len(decisions.id_suffix):
                    extra = decisions.id_suffix.reindex(part["_rid"]).to_numpy()
                    has = pd.notna(extra)
                    if has.any():
                        ids = part["source_record_id"].astype("string").to_numpy(dtype=object)
                        ids[has] = [f"{i}{e}" for i, e in zip(ids[has], extra[has], strict=True)]
                        part["source_record_id"] = ids
                reasons = (
                    part["_flags"].astype("object")
                    if "_flags" in part
                    else pd.Series(None, index=part.index, dtype="object")
                )
                for code, rids in decisions.reasons.items():
                    reasons = append_reason(reasons, part["_rid"].isin(rids).to_numpy(), code)
                part["outlier_reasons"] = reasons.map(lambda r: r.split(",") if isinstance(r, str) else None)
                part["is_outlier"] = part["outlier_reasons"].notna()
                if hasattr(mod, "finish_part"):
                    mod.finish_part(part, report, ctx)
                report.add_count("outliers_flagged", int(part["is_outlier"].sum()))
                out = conform(part, mod.OUTPUT_TYPES)
                writer.write_table(pa.Table.from_pandas(out, schema=schema, preserve_index=False))
                written += len(out)
        # Only a complete file replaces the cleaned output: a run that stops part-way leaves none.
        os.replace(partial, final)
        report.add_count("stored_rows", written)
        return ChunkedResult(rows_read, written, final)
    finally:
        report.accumulate = False
        shutil.rmtree(tmp, ignore_errors=True)
        final.with_name(final.name + ".partial").unlink(missing_ok=True)
