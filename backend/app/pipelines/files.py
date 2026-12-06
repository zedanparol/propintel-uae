"""Raw-file registration. Raw files are copied byte-for-byte into
data/raw/<source>/<dataset>/ and never modified; a sidecar JSON records where the
file came from. Cleaned outputs live separately under data/processed/."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from app.core.config import get_settings

_SAFE = re.compile(r"[^A-Za-z0-9._-]+")


def sha256_of(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while block := fh.read(chunk):
            h.update(block)
    return h.hexdigest()


@dataclass(frozen=True)
class RawFile:
    source_key: str
    dataset: str
    original_filename: str
    stored_path: str  # relative to the data directory
    sha256: str
    size_bytes: int
    retrieved_at: str  # ISO 8601, UTC
    retrieval_method: str  # download | upload | manual
    source_url: str | None
    licence: str | None
    notes: str | None

    def to_dict(self) -> dict:
        return asdict(self)


def register_raw_file(
    src: Path,
    *,
    source_key: str,
    dataset: str,
    retrieval_method: str,
    retrieved_at: datetime | None = None,
    source_url: str | None = None,
    licence: str | None = None,
    notes: str | None = None,
    data_dir: Path | None = None,
) -> RawFile:
    """Copy `src` into the raw store (idempotent: the same bytes are stored once)."""
    if retrieval_method not in {"download", "upload", "manual"}:
        raise ValueError("retrieval_method must be download, upload or manual")
    src = Path(src)
    if not src.is_file():
        raise FileNotFoundError(src)
    data_dir = Path(data_dir or get_settings().data_dir)
    digest = sha256_of(src)
    retrieved = (retrieved_at or datetime.now(UTC)).astimezone(UTC)
    target_dir = data_dir / "raw" / source_key / dataset
    target_dir.mkdir(parents=True, exist_ok=True)

    existing = sorted(target_dir.glob(f"*_{digest[:12]}_*"))
    existing = [p for p in existing if not p.name.endswith(".provenance.json")]
    if existing:
        target = existing[0]
        sidecar = target.with_name(target.name + ".provenance.json")
        if sidecar.exists():
            return RawFile(**json.loads(sidecar.read_text(encoding="utf-8")))
    else:
        safe_name = _SAFE.sub("_", src.name)[:120]
        target = target_dir / f"{retrieved:%Y%m%d}_{digest[:12]}_{safe_name}"
        shutil.copyfile(src, target)

    raw = RawFile(
        source_key=source_key,
        dataset=dataset,
        original_filename=src.name,
        stored_path=target.relative_to(data_dir).as_posix(),
        sha256=digest,
        size_bytes=target.stat().st_size,
        retrieved_at=retrieved.isoformat(timespec="seconds"),
        retrieval_method=retrieval_method,
        source_url=source_url,
        licence=licence,
        notes=notes,
    )
    target.with_name(target.name + ".provenance.json").write_text(json.dumps(raw.to_dict(), indent=2), encoding="utf-8")
    return raw
