"""The Data Sources catalogue: the source register (how each source can be accessed, its
licence, its checked status) joined with what this installation has actually imported, read
from the pipeline's own provenance files and run manifests. Nothing here is estimated: a source
with no files says so."""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path
from typing import Any

from app.pipelines.sources import SOURCES

ACCESS_LABEL = {
    "documented_api": "Documented API",
    "official_file_download": "Official file download",
    "undocumented_web_endpoint": "Undocumented web endpoint",
    "manual_download": "Manual download, then import",
    "unavailable": "Not available",
}


def _read(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _raw_files(raw_dir: Path) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = defaultdict(list)
    if not raw_dir.is_dir():
        return out
    for p in sorted(raw_dir.glob("*/*/*.provenance.json")):
        m = _read(p)
        if not m or not m.get("source_key"):
            continue
        out[str(m["source_key"])].append(
            {
                "dataset": m.get("dataset"),
                "file": m.get("original_filename"),
                "retrieved_at": m.get("retrieved_at"),
                "retrieval_method": m.get("retrieval_method"),
                "size_bytes": m.get("size_bytes"),
                "sha256": str(m.get("sha256") or "")[:12] or None,
                "licence": m.get("licence"),
            }
        )
    return out


def _imports(processed_dir: Path) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = defaultdict(list)
    if not processed_dir.is_dir():
        return out
    for p in sorted(processed_dir.rglob("manifest.json")):
        m = _read(p)
        if not m or not m.get("source_key"):
            continue
        report = m.get("report") or {}
        counts = report.get("counts") or {}
        out[str(m["source_key"])].append(
            {
                "dataset": m.get("dataset"),
                "version": m.get("version_label"),
                "status": report.get("status"),
                "finished_at": report.get("finished_at"),
                "raw_rows": counts.get("raw_rows"),
                "stored_rows": counts.get("stored_rows"),
                "period_start": m.get("reporting_period_start"),
                "period_end": m.get("reporting_period_end"),
                "is_demo": bool(m.get("is_demo")),
                "issues": len(report.get("issues") or []),
            }
        )
    return out


def catalogue(data_dir: Path) -> dict[str, Any]:
    raw = _raw_files(data_dir / "raw")
    runs = _imports(data_dir / "processed")
    sources: list[dict[str, Any]] = []
    for key, s in SOURCES.items():
        files = raw.get(key, [])
        imports = runs.get(key, [])
        ok = [r for r in imports if r["status"] == "succeeded"]
        state = "imported" if ok else "downloaded" if files else "not_imported"
        sources.append(
            {
                **asdict(s),
                "access_label": ACCESS_LABEL.get(s.access_method, s.access_method),
                "local": {"state": state, "raw_files": files, "imports": imports},
            }
        )
    states = [x["local"]["state"] for x in sources]
    return {
        "sources": sources,
        "summary": {
            "registered": len(sources),
            "imported": states.count("imported"),
            "downloaded_only": states.count("downloaded"),
            "not_imported": states.count("not_imported"),
        },
        "note": (
            "Register facts come from the source checks recorded in docs/data-sources.md. Local files and "
            "imports are read from this installation's data folder; another installation shows its own."
        ),
    }
