"""Run bookkeeping shared by every pipeline: the transformation log, aggregated
validation issues, row accounting, and the manifest/report written next to the
cleaned output."""

from __future__ import annotations

import json
from collections import OrderedDict
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

SEVERITIES = ("error", "warning", "info")
MAX_SAMPLES = 5


def _add(a: int | None, b: int | None) -> int | None:
    return None if a is None and b is None else (a or 0) + (b or 0)


@dataclass
class Step:
    order: int
    name: str
    description: str
    rows_in: int | None
    rows_out: int | None
    params: dict[str, Any] = field(default_factory=dict)


@dataclass
class Issue:
    severity: str
    code: str
    field: str | None
    message: str
    count: int
    sample_rows: list[dict] = field(default_factory=list)


class SchemaError(ValueError):
    """The file does not have the columns this dataset requires."""


class RunReport:
    def __init__(self, dataset: str, source_key: str) -> None:
        self.dataset = dataset
        self.source_key = source_key
        self.started_at = datetime.now(UTC)
        self.finished_at: datetime | None = None
        self.steps: list[Step] = []
        self.issues: OrderedDict[tuple[str, str | None], Issue] = OrderedDict()
        self.rejected: dict[str, int] = {}
        self.counts: dict[str, int] = {}
        self.profile: dict[str, Any] = {}
        self.status = "running"
        # While a large file is cleaned chunk by chunk, each chunk records the same steps; with
        # `accumulate` on they are merged into one step per name (rows and counts summed).
        self.accumulate = False

    def step(
        self,
        name: str,
        description: str,
        rows_in: int | None,
        rows_out: int | None,
        counts: dict[str, int] | None = None,
        **params: Any,
    ) -> None:
        """Record a transformation step. `counts` are row counters: when the same step is
        recorded again for another chunk of the file, they are added up. Every other
        param is a setting and keeps its first value."""
        counts = {k: int(v) for k, v in (counts or {}).items()}
        if self.accumulate:
            for existing in self.steps:
                if existing.name == name:
                    existing.rows_in = _add(existing.rows_in, rows_in)
                    existing.rows_out = _add(existing.rows_out, rows_out)
                    for key, value in counts.items():
                        existing.params[key] = int(existing.params.get(key, 0)) + value
                    for key, value in params.items():
                        existing.params.setdefault(key, value)
                    return
        self.steps.append(Step(len(self.steps) + 1, name, description, rows_in, rows_out, {**params, **counts}))

    def find_step(self, name: str) -> Step | None:
        return next((s for s in self.steps if s.name == name), None)

    def add_count(self, name: str, n: int) -> None:
        self.counts[name] = self.counts.get(name, 0) + int(n)

    def issue(
        self,
        severity: str,
        code: str,
        message: str,
        count: int,
        field: str | None = None,
        samples: list[dict] | None = None,
    ) -> None:
        if severity not in SEVERITIES:
            raise ValueError(severity)
        if count <= 0:
            return
        key = (code, field)
        if key in self.issues:
            existing = self.issues[key]
            existing.count += count
            if samples and len(existing.sample_rows) < MAX_SAMPLES:
                existing.sample_rows.extend(samples[: MAX_SAMPLES - len(existing.sample_rows)])
        else:
            self.issues[key] = Issue(severity, code, field, message, count, samples or [])

    def reject(
        self, df: pd.DataFrame, mask: pd.Series, code: str, message: str, field: str | None, columns: list[str]
    ) -> pd.DataFrame:
        """Remove rows that cannot be used, recording why and a few examples."""
        from app.pipelines.normalize import sample_rows

        mask = mask.fillna(False).astype(bool)
        n = int(mask.sum())
        if n:
            self.issue("error", code, message, n, field, sample_rows(df, mask, columns))
            self.rejected[code] = self.rejected.get(code, 0) + n
        return df.loc[~mask]

    def finish(self, status: str = "succeeded") -> None:
        self.status = status
        self.finished_at = datetime.now(UTC)

    def to_dict(self) -> dict[str, Any]:
        return {
            "dataset": self.dataset,
            "source_key": self.source_key,
            "status": self.status,
            "started_at": self.started_at.isoformat(timespec="seconds"),
            "finished_at": self.finished_at.isoformat(timespec="seconds") if self.finished_at else None,
            "counts": self.counts,
            "rejected": self.rejected,
            "steps": [asdict(s) for s in self.steps],
            "issues": [asdict(i) for i in self.issues.values()],
            "profile": self.profile,
        }


def profile_frame(df: pd.DataFrame, categorical: list[str], numeric: list[str], dates: list[str]) -> dict[str, Any]:
    """Missing values, category frequencies, numeric distribution and date coverage."""
    out: dict[str, Any] = {"rows": len(df), "missing": {}, "categories": {}, "numeric": {}, "dates": {}}
    for col in df.columns:
        miss = int(df[col].isna().sum())
        if miss:
            out["missing"][col] = {"count": miss, "pct": round(miss / max(len(df), 1) * 100, 2)}
    for col in categorical:
        if col in df:
            vc = df[col].value_counts(dropna=False).head(25)
            out["categories"][col] = {("(missing)" if pd.isna(k) else str(k)): int(v) for k, v in vc.items()}
    for col in numeric:
        if col in df and df[col].notna().any():
            s = df[col].dropna().astype(float)
            q = s.quantile([0.01, 0.25, 0.5, 0.75, 0.99])
            out["numeric"][col] = {
                "min": float(s.min()),
                "p01": float(q[0.01]),
                "p25": float(q[0.25]),
                "median": float(q[0.5]),
                "p75": float(q[0.75]),
                "p99": float(q[0.99]),
                "max": float(s.max()),
                "count": int(s.size),
            }
    for col in dates:
        if col in df and df[col].notna().any():
            out["dates"][col] = {"earliest": str(df[col].min().date()), "latest": str(df[col].max().date())}
    return out


def _int_types() -> dict:
    import pyarrow as pa

    return {
        pa.int8(): pd.Int8Dtype(),
        pa.int16(): pd.Int16Dtype(),
        pa.int32(): pd.Int32Dtype(),
        pa.int64(): pd.Int64Dtype(),
    }


_INT_TYPES = _int_types()


def profile_parquet(path: Path, categorical: list[str], numeric: list[str], dates: list[str]) -> dict[str, Any]:
    """profile_frame for a cleaned file too large to load at once: one column at a time."""
    import pyarrow.parquet as pq

    pf = pq.ParquetFile(path)
    rows = pf.metadata.num_rows
    out: dict[str, Any] = {"rows": rows, "missing": {}, "categories": {}, "numeric": {}, "dates": {}}
    for col in pf.schema_arrow.names:
        # Integer columns with gaps come back as nullable integers, not floats ('2', not '2.0').
        series = pf.read(columns=[col]).column(0).to_pandas(types_mapper=_INT_TYPES.get)
        one = profile_frame(
            series.to_frame(col),
            [col] if col in categorical else [],
            [col] if col in numeric else [],
            [col] if col in dates else [],
        )
        for section in ("missing", "categories", "numeric", "dates"):
            out[section].update(one[section])
    return out


def write_outputs(
    df: pd.DataFrame | None,
    report: RunReport,
    manifest: dict[str, Any],
    out_dir: Path,
    parquet: Path | None = None,
) -> dict[str, str]:
    """Write cleaned Parquet (unless `parquet` was already written chunk by chunk), the JSON
    manifest and a Markdown validation report."""
    out_dir.mkdir(parents=True, exist_ok=True)
    if parquet is None:
        parquet = out_dir / "cleaned.parquet"
        (df if df is not None else pd.DataFrame()).to_parquet(parquet, index=False)
    full = {**manifest, "report": report.to_dict(), "outputs": {"parquet": parquet.name}}
    (out_dir / "manifest.json").write_text(json.dumps(full, indent=2, default=str), encoding="utf-8")
    (out_dir / "validation-report.md").write_text(render_markdown(full), encoding="utf-8")
    return {
        "parquet": str(parquet),
        "manifest": str(out_dir / "manifest.json"),
        "report": str(out_dir / "validation-report.md"),
    }


def render_markdown(m: dict[str, Any]) -> str:
    r = m["report"]
    files = m.get("raw_files") or ([m["raw_file"]] if m.get("raw_file") else [{}])
    raw = files[0]
    lines = [f"# Validation report: {r['dataset']}", "", f"- Source: {m.get('source_name', r['source_key'])}"]
    for f in files:
        digest = str(f.get("sha256", ""))[:16]
        lines.append(f"- File: `{f.get('original_filename')}` (SHA-256 `{digest}…`, {f.get('size_bytes', 0):,} bytes)")
    lines += [
        f"- Retrieved: {raw.get('retrieved_at')} by {raw.get('retrieval_method')}",
        f"- Licence: {raw.get('licence') or 'not recorded'}",
        f"- Dataset version: `{m.get('version_label')}`",
        "- Reporting period in the data: "
        + (
            m["reporting_period_note"]
            if m.get("reporting_period_note")
            else f"{m.get('reporting_period_start')} to {m.get('reporting_period_end')}"
        ),
        f"- Status: **{r['status']}**",
        "",
        "## Row accounting",
        "",
        "| Stage | Rows |",
        "| --- | ---: |",
    ]
    lines += [f"| {k.replace('_', ' ')} | {v:,} |" for k, v in r["counts"].items()]
    if r["rejected"]:
        lines += ["", "Rejected rows by reason:", ""] + [f"- `{k}`: {v:,}" for k, v in r["rejected"].items()]
    lines += [
        "",
        "## Transformations, in order",
        "",
        "| # | Step | Rows in | Rows out | What it did |",
        "| ---: | --- | ---: | ---: | --- |",
    ]
    for s in r["steps"]:
        rin = "" if s["rows_in"] is None else f"{s['rows_in']:,}"
        rout = "" if s["rows_out"] is None else f"{s['rows_out']:,}"
        lines.append(f"| {s['order']} | {s['name']} | {rin} | {rout} | {s['description']} |")
    lines += ["", "## Issues", ""]
    if not r["issues"]:
        lines.append("No issues found.")
    else:
        lines += ["| Severity | Code | Field | Rows | Message |", "| --- | --- | --- | ---: | --- |"]
        lines += [
            f"| {i['severity']} | `{i['code']}` | {i['field'] or ''} | {i['count']:,} | {i['message']} |"
            for i in r["issues"]
        ]
    prof = r.get("profile", {})
    if prof.get("dates"):
        lines += ["", "## Coverage", ""] + [
            f"- `{c}`: {d['earliest']} to {d['latest']}" for c, d in prof["dates"].items()
        ]
    if prof.get("missing"):
        lines += ["", "## Missing values", "", "| Column | Missing | % |", "| --- | ---: | ---: |"]
        lines += [f"| {c} | {v['count']:,} | {v['pct']} |" for c, v in prof["missing"].items()]
    lines.append("")
    return "\n".join(lines)
