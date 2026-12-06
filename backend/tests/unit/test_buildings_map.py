"""Buildings pipeline and map export, on SYNTHETIC footprints (never shown as real)."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import shapely

from app.maps.export_buildings import export
from app.pipelines.run import ingest_file


def _square(lon: float, lat: float, d: float = 0.0002) -> bytes:
    return shapely.to_wkb(shapely.box(lon, lat, lon + d, lat + d))


def _write(path: Path) -> Path:
    rows = [
        # published height
        {
            "id": "syn-a",
            "names": {"primary": "Synthetic Tower", "common": [("en", "Synthetic Tower")], "rules": None},
            "height": 150.0,
            "num_floors": 40,
            "geometry": _square(55.14, 25.08),
        },
        # floors only -> estimate
        {"id": "syn-b", "names": None, "height": None, "num_floors": 10, "geometry": _square(55.141, 25.081)},
        # nothing known -> unknown, drawn at 6 m
        {
            "id": "syn-c",
            "names": {"primary": "برج تجريبي", "common": None, "rules": None},
            "height": None,
            "num_floors": None,
            "geometry": _square(55.142, 25.082),
        },
        # implausible height -> flagged, treated as unknown
        {"id": "syn-d", "names": None, "height": 5000.0, "num_floors": None, "geometry": _square(55.143, 25.083)},
        # invalid geometry -> rejected
        {
            "id": "syn-e",
            "names": None,
            "height": 10.0,
            "num_floors": None,
            "geometry": shapely.to_wkb(shapely.Polygon([(0, 0), (1, 1), (1, 0), (0, 1)])),
        },
    ]
    df = pd.DataFrame(rows)
    df["sources"] = [[{"dataset": "Synthetic"}]] * len(df)
    df["is_underground"] = False
    pq.write_table(pa.Table.from_pandas(df, preserve_index=False), path)
    return path


def test_heights_are_labelled_by_basis_and_cells_are_exported(tmp_path: Path) -> None:
    m = ingest_file(
        "buildings",
        _write(tmp_path / "b.parquet"),
        source_key="overture_buildings",
        retrieval_method="download",
        data_dir=tmp_path / "d",
    )
    assert m["status"] == "succeeded"
    report = json.loads(Path(m["outputs"]["manifest"]).read_text(encoding="utf-8"))["report"]
    assert report["rejected"] == {"bad_geometry": 1}
    df = pd.read_parquet(m["outputs"]["parquet"]).set_index("source_record_id")
    assert (df.loc["syn-a", "height_basis"], df.loc["syn-a", "render_height_m"]) == ("published", 150.0)
    assert (df.loc["syn-b", "height_basis"], df.loc["syn-b", "render_height_m"]) == ("estimated_from_floors", 32.0)
    assert (df.loc["syn-c", "height_basis"], df.loc["syn-c", "render_height_m"]) == ("unknown", 6.0)
    assert df.loc["syn-c", "name_ar"] == "برج تجريبي" and pd.isna(df.loc["syn-c", "name_en"])
    assert df.loc["syn-d", "height_basis"] == "unknown" and list(df.loc["syn-d", "outlier_reasons"]) == [
        "implausible_height"
    ]
    assert 400 < df.loc["syn-a", "footprint_sqm"] < 500  # 0.0002 deg square at 25 N is about 450 m2

    index = export(Path(m["outputs"]["parquet"]), tmp_path / "map", data_dir=tmp_path / "d")
    assert index["buildings"] == 4 and index["records"]["status"] == "not_loaded"
    features = [
        f for p in (tmp_path / "map" / "cells").glob("*.json") for f in json.loads(p.read_text("utf-8"))["features"]
    ]
    props = {f["properties"]["id"]: f["properties"] for f in features}
    assert props["syn-a"]["b"] == "p" and props["syn-b"]["b"] == "e" and props["syn-c"]["b"] == "u"
    assert props["syn-a"]["n"] == "Synthetic Tower" and "r" not in props["syn-a"]
    names = json.loads((tmp_path / "map" / "names.json").read_text("utf-8"))
    assert {n[0] for n in names} == {"syn-a", "syn-c"}


def test_a_building_with_parts_is_drawn_part_by_part(tmp_path: Path) -> None:
    b = ingest_file(
        "buildings",
        _write(tmp_path / "b.parquet"),
        source_key="overture_buildings",
        retrieval_method="download",
        data_dir=tmp_path / "d",
    )
    parts = pd.DataFrame(
        [
            {
                "id": "part-1",
                "building_id": "syn-c",
                "names": None,
                "height": 300.0,
                "num_floors": None,
                "geometry": _square(55.142, 25.082, 0.0001),
            },
            {
                "id": "part-2",
                "building_id": "syn-c",
                "names": None,
                "height": 40.0,
                "num_floors": None,
                "geometry": _square(55.1421, 25.0821, 0.0001),
            },
        ]
    )
    parts["sources"] = [[{"dataset": "Synthetic"}]] * len(parts)
    parts["is_underground"] = False
    path = tmp_path / "parts.parquet"
    pq.write_table(pa.Table.from_pandas(parts, preserve_index=False), path)
    p = ingest_file(
        "building_parts", path, source_key="overture_buildings", retrieval_method="download", data_dir=tmp_path / "d"
    )
    index = export(
        Path(b["outputs"]["parquet"]), tmp_path / "map", data_dir=tmp_path / "d", parts=Path(p["outputs"]["parquet"])
    )
    assert index["buildings_drawn_from_parts"] == 1
    features = [
        f for c in (tmp_path / "map" / "cells").glob("*.json") for f in json.loads(c.read_text("utf-8"))["features"]
    ]
    drawn = {f["properties"]["id"]: f["properties"] for f in features}
    assert "syn-c" not in drawn  # replaced by its parts
    assert drawn["part-1"]["pid"] == "syn-c" and drawn["part-1"]["h"] == 300.0 and drawn["part-1"]["b"] == "p"
    assert drawn["part-1"]["na"] == "برج تجريبي"  # the parts carry their building's name


def test_dld_sales_are_linked_by_unique_building_name(tmp_path: Path) -> None:
    from tests.unit.test_dubai_data_layouts import _dd_sale

    data = tmp_path / "d"
    b = ingest_file(
        "buildings",
        _write(tmp_path / "b.parquet"),
        source_key="overture_buildings",
        retrieval_method="download",
        data_dir=data,
    )
    rows = [_dd_sale(i, building_name_en="SYNTHETIC  TOWER") for i in range(25)]  # case and spacing differ
    rows += [_dd_sale(i, building_name_en="Somewhere Else") for i in range(25, 30)]
    sales = tmp_path / "sales.csv"
    pd.DataFrame(rows).to_csv(sales, index=False)
    assert ingest_file("sales", sales, source_key="dubai_data_dld", data_dir=data)["status"] == "succeeded"

    index = export(Path(b["outputs"]["parquet"]), tmp_path / "map", data_dir=data)
    assert index["records"]["status"] == "loaded" and index["records"]["linked_buildings"] == 1
    assert index["records"]["linked_sales"] == 25
    records = {
        k: v for c in (tmp_path / "map" / "records").glob("*.json") for k, v in json.loads(c.read_text("utf-8")).items()
    }
    rec = records["syn-a"]
    assert rec["match"] == "matched by building name" and rec["sales_count"] == 25
    assert rec["median_price_per_sqft_recent"] is not None and len(rec["sales"]) == 25


def test_grid_heights_fill_only_unknown_buildings_and_are_labelled(tmp_path: Path) -> None:
    import numpy as np

    rasterio = pytest.importorskip("rasterio", reason="optional maps extra: pip install -e .[maps]")
    from rasterio.transform import from_origin

    from app.maps.heights import estimate_unknown_heights

    raster = tmp_path / "grid.tif"
    grid = np.full((40, 40), 2.0, dtype="float32")  # 2 m: below the 3 m floor, left unknown
    grid[:, 20:] = 24.5  # eastern half: 24.5 m average building height
    with rasterio.open(
        raster,
        "w",
        driver="GTiff",
        height=40,
        width=40,
        count=1,
        dtype="float32",
        crs="EPSG:4326",
        transform=from_origin(55.1395, 25.0905, 0.0001, 0.0001),
    ) as dst:
        dst.write(grid, 1)
    df = pd.DataFrame(
        {
            "height_basis": ["published", "unknown", "unknown"],
            "render_height_m": [150.0, 6.0, 6.0],
            "centroid_lon": [55.1420, 55.1420, 55.1397],  # the last one sits in the 2 m western half
            "centroid_lat": [25.0890, 25.0890, 25.0890],
        }
    )
    out, stats = estimate_unknown_heights(df, raster)
    assert out["height_basis"].tolist() == ["published", "estimated_from_grid", "unknown"]
    assert out["render_height_m"].tolist() == [150.0, 24.5, 6.0]
    assert stats["filled_from_grid"] == 1 and stats["left_unknown"] == 1
