"""Download Overture Maps layers for a bounding box and register the raw files.

Overture publishes GeoParquet releases on public cloud storage (no key). The
`overturemaps` tool (optional dependency group "maps") reads only the files that
intersect the bounding box. The downloaded file is kept unchanged under data/raw with
its provenance: release, bounding box, licence (ODbL) and source URL.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

from app.core.config import get_settings
from app.pipelines.files import RawFile, register_raw_file

RELEASE = re.compile(r"\d{4}-\d{2}-\d{2}\.\d+")
S3_PATH = "s3://overturemaps-us-west-2/release/{release}/theme={theme}/type={kind}/"
# Overture type -> (theme, source key, dataset, licence as recorded in the raw sidecar)
LAYERS = {
    "building": ("buildings", "overture_buildings", "buildings", "ODbL 1.0"),
    "building_part": ("buildings", "overture_buildings", "building_parts", "ODbL 1.0"),
    "place": ("places", "overture_places", "places", "CDLA-Permissive-2.0 / Apache-2.0 / CC0-1.0 (per record)"),
    "division_area": ("divisions", "overture_divisions", "division_areas", "ODbL 1.0 / CC BY 4.0 (per record)"),
    "segment": ("transportation", "overture_transportation", "road_segments", "ODbL 1.0"),
}
# Bounding boxes used so far (west, south, east, north).
BBOXES = {
    "dubai": (54.89, 24.79, 55.65, 25.36),  # Dubai emirate's built-up area, with some coast and neighbours
    "dubai_marina_pilot": (55.12, 25.06, 55.16, 25.10),
}


def _cli() -> str:
    exe = Path(sys.executable).with_name("overturemaps.exe" if sys.platform == "win32" else "overturemaps")
    found = shutil.which("overturemaps") or (str(exe) if exe.exists() else None)
    if not found:
        raise RuntimeError("The overturemaps tool is not installed: pip install -e '.[maps]'")
    return found


def fetch_buildings(
    area: str,
    release: str,
    *,
    kind: str = "building",
    data_dir: Path | None = None,
    existing_file: Path | None = None,
) -> RawFile:
    """Download (or take an already downloaded) GeoParquet for `area` and register it."""
    if kind not in ("building", "building_part"):
        raise ValueError(f"Not an Overture building type: {kind!r}")
    return fetch_layer(area, release, kind=kind, data_dir=data_dir, existing_file=existing_file)


def fetch_layer(
    area: str,
    release: str,
    *,
    kind: str,
    data_dir: Path | None = None,
    existing_file: Path | None = None,
) -> RawFile:
    """Any Overture type in LAYERS: download (or take an existing file) and register it as raw data."""
    if kind not in LAYERS:
        raise ValueError(f"Unsupported Overture type: {kind!r}")
    theme, source_key, dataset, licence = LAYERS[kind]
    data_dir = Path(data_dir or get_settings().data_dir)
    west, south, east, north = BBOXES[area]
    target = existing_file
    if target is None:
        tmp = data_dir / "tmp" / "overture"
        tmp.mkdir(parents=True, exist_ok=True)
        target = tmp / f"{area}_{kind}_{release}.parquet"
        if not RELEASE.fullmatch(release):
            raise ValueError(f"Not an Overture release name: {release!r}")
        subprocess.run(  # noqa: S603 - fixed program, arguments validated above (no shell)
            [
                _cli(),
                "download",
                f"--bbox={west},{south},{east},{north}",
                *("-f", "geoparquet", "-t", kind, "-r", release, "-o", str(target)),
            ],
            check=True,
        )
    return register_raw_file(
        target,
        source_key=source_key,
        dataset=dataset,
        retrieval_method="download",
        source_url=S3_PATH.format(release=release, theme=theme, kind=kind),
        licence=licence,
        notes=f"Overture release {release}, type {kind}, area {area}, bbox {west},{south},{east},{north}.",
        data_dir=data_dir,
    )
