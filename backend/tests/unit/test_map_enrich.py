"""Names, places and appearance for map buildings (app.maps.enrich), on synthetic layers."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import shapely
import shapely.geometry as sg

from app.maps.enrich import GLASS, RENDER, VILLA, appearance, clean_place_name, enrich, kind_of


def _square(x: float, y: float, d: float = 0.0004) -> sg.Polygon:
    return sg.box(x, y, x + d, y + d)


def _buildings() -> pd.DataFrame:
    rows = [
        # id, polygon, height, class, subtype, official name
        ("tower", _square(55.1000, 25.1000), 150.0, "apartments", "residential", None),
        ("hotel", _square(55.1010, 25.1000), 40.0, None, None, None),
        ("villa", _square(55.1020, 25.1000), 7.0, "house", "residential", None),
        ("famous", _square(55.1030, 25.1000), 300.0, None, None, "Marina Crown"),
        ("lonely", _square(55.2000, 25.2000), 6.0, None, None, None),
    ]
    polys = [r[1] for r in rows]
    return pd.DataFrame(
        {
            "source_record_id": [r[0] for r in rows],
            "geometry_wkb": shapely.to_wkb(polys),
            "centroid_lon": [p.centroid.x for p in polys],
            "centroid_lat": [p.centroid.y for p in polys],
            "render_height_m": [r[2] for r in rows],
            "building_class": [r[3] for r in rows],
            "subtype": [r[4] for r in rows],
            "name_en": [r[5] for r in rows],
        }
    )


def _write(path: Path, data: dict) -> Path:
    pq.write_table(pa.table(data), path)
    return path


def _names(en: str | None, ar: str | None = None) -> dict:
    common = [(k, v) for k, v in (("en", en), ("ar", ar)) if v]
    return {"primary": en or ar, "common": common or None, "rules": None}


def _layers(tmp_path: Path) -> tuple[Path, Path, Path]:
    places = [
        # inside the tower: a shop (never names a building) and the tower's own entry
        (55.1002, 25.1002, "Joe's Barber Shop", "barber", 0.9),
        (55.1001, 25.1001, "Sky Gardens Tower, Dubai Marina, Dubai", "historic_site", 0.8),
        # inside the "hotel" footprint
        (55.1012, 25.1002, "Seaview Grand Hotel", "hotel", 0.95),
        # a holiday-home operator listed as a hotel inside the villa: must not name it
        (55.1022, 25.1002, "Sky Nest Holiday Homes", "hotel", 0.9),
        # names a famous building elsewhere: must not rename "famous" (already named) nor others
        (55.1031, 25.1001, "Marina Crown Tower", "historic_site", 0.9),
        # low confidence: ignored for naming
        (55.2001, 25.2001, "Ghost Residence", "historic_site", 0.2),
    ]
    p = _write(
        tmp_path / "places.parquet",
        {
            "id": [f"p{i}" for i in range(len(places))],
            "geometry": shapely.to_wkb([sg.Point(x, y) for x, y, *_ in places]),
            "confidence": [c for *_, c in places],
            "names": [_names(n) for _, _, n, _, _ in places],
            "taxonomy": [{"primary": cat, "hierarchy": [cat], "alternates": None} for _, _, _, cat, _ in places],
            "websites": [["https://example.test"] if i == 2 else None for i in range(len(places))],
            "operating_status": ["open"] * len(places),
        },
    )
    a = _write(
        tmp_path / "areas.parquet",
        {
            "names": [_names("Dubai Marina", "مرسى دبي"), _names("Big Macrohood")],
            "subtype": ["neighborhood", "macrohood"],
            "geometry": shapely.to_wkb([sg.box(55.09, 25.09, 55.11, 25.11), sg.box(55.0, 25.0, 55.3, 25.3)]),
            "is_land": [True, True],
        },
    )
    r = _write(
        tmp_path / "roads.parquet",
        {
            "names": [_names("Al Marsa Street", "شارع المرسى"), _names("Footpath")],
            "class": ["secondary", "footway"],
            "geometry": shapely.to_wkb(
                [
                    sg.LineString([(55.0990, 25.0997), (55.1050, 25.0997)]),
                    sg.LineString([(55.2, 25.1999), (55.21, 25.1999)]),
                ]
            ),
        },
    )
    return p, a, r


def test_clean_place_name() -> None:
    assert clean_place_name("SBK/Al Idreesi Building, Al Barsha 1, Al Barsha") == "SBK/Al Idreesi Building"
    assert clean_place_name("al mutawa building al barsha") == "Al Mutawa Building Al Barsha"
    assert clean_place_name("Primelinks Building Contracting LLC") is None
    assert clean_place_name("Al Attar Tower Dubai UAE") == "Al Attar Tower"


def test_kind_and_appearance() -> None:
    assert kind_of("house", "residential", None) == "v"
    assert kind_of(None, None, "shopping_mall") == "m"
    assert kind_of(None, "industrial", None) == "i"
    assert kind_of(None, None, None) == "u"
    colour, windows = appearance("x", "a", 150.0, None)
    assert colour in GLASS and windows == "g"
    colour, windows = appearance("x", "a", 20.0, None)
    assert colour in RENDER and windows == "s"
    colour, windows = appearance("x", "v", 7.0, None)
    assert colour in VILLA and windows == ""
    # a recorded facade colour wins; stable per id
    assert appearance("x", "a", 20.0, "#dd192b") == ("#DD192B", "s")
    assert appearance("same", "a", 150.0, None) == appearance("same", "a", 150.0, None)


def test_enrich_names_places_areas_streets(tmp_path: Path) -> None:
    places, areas, roads = _layers(tmp_path)
    e = enrich(_buildings(), places, areas, roads)
    t = e.table

    # the tower is named by its own entry, not by the barber inside it
    assert t.loc["tower", "place_name"] == "Sky Gardens Tower"
    assert e.places["tower"]["n"] == 2
    assert t.loc["hotel", "place_name"] == "Seaview Grand Hotel"
    assert t.loc["hotel", "kind"] == "h"
    assert e.places["hotel"]["top"][0] == ["Seaview Grand Hotel", "hotel", "https://example.test"]
    # operators, famous names elsewhere and low-confidence entries never name a building
    assert pd.isna(t.loc["villa", "place_name"])
    assert pd.isna(t.loc["famous", "place_name"])
    assert pd.isna(t.loc["lonely", "place_name"])

    # smallest containing area wins; footways are not streets
    assert e.areas[t.loc["tower", "area"]][0] == "Dubai Marina"
    assert e.areas[t.loc["lonely", "area"]][0] == "Big Macrohood"
    assert e.roads[t.loc["tower", "road"]] == ["Al Marsa Street", "شارع المرسى"]
    assert t.loc["lonely", "road"] == -1

    assert e.stats["named_in_overture"] == 1
    assert e.stats["named_total"] == 3


def test_enrich_without_layers_still_colours() -> None:
    e = enrich(_buildings(), None, None, None)
    assert set(e.table["kind"]) <= {"a", "v", "u"}
    assert e.table["colour"].str.match(r"^#[0-9A-F]{6}$").all()
    assert e.places == {} and e.areas == [] and e.roads == []
