"""Names, places and appearance for map buildings, from open Overture layers.

Only 1.7% of Overture buildings in Dubai carry a name. This module adds, per building:

* A name from a place, when a place that names a whole building sits inside its footprint
  (or within ~20 m of it, if no other building is closer). Only building-level places count:
  hotels, malls, hospitals, schools, stations, and entries whose own name is a building name
  ("... Tower", "... Building", "... Residence"). A shop or office inside a tower never names it.
* The places inside it (up to 8, with category and website), for the details panel.
* Its neighbourhood (the smallest Overture division area containing it) and nearest named
  street within ~70 m, so buildings without a name get an honest description such as
  "Villa · Al Barsha 2" rather than an invented name.
* A kind code and a realistic colour (Overture facade colour when present; otherwise a
  palette by kind and height with deterministic per-building variation).

Nothing here is presented as an official name: the map labels each name with its source.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import shapely

# Degrees at Dubai's latitude: 1e-5 deg is about 1.1 m (lat) and 1.0 m (lon).
NEAR_PLACE_DEG = 0.0002  # ~20 m
NEAR_ROAD_DEG = 0.0007  # ~70 m
MAX_PLACES_LISTED = 8
MIN_CONFIDENCE = 0.5

# Place categories that name the whole building they occupy.
BUILDING_CATEGORIES = {
    "hotel", "resort", "beach_resort", "service_apartment", "apartment", "condominium", "housing_cooperative",
    "hospital", "shopping_mall", "college_university", "campus_building", "school", "private_school",
    "high_school", "middle_school", "elementary_school", "public_school", "preschool", "museum", "art_museum",
    "history_museum", "science_museum", "stadium_arena", "football_stadium", "airport_terminal",
    "train_station", "metro_station", "police_station", "fire_station", "government_office", "mosque",
    "church", "hindu_temple", "landmark_and_historical_building",
}  # fmt: skip
# Categories whose entries are often buildings themselves when the name says so.
NAME_CATEGORIES = {
    "historic_site",
    "lodging",
    "apartment",
    "service_apartment",
    "condominium",
    "landmark_and_historical_building",
}
BUILDING_NAME = re.compile(
    r"\b(tower|towers|building|bldg\.?|residence|residences|residency|heights|apartments|plaza|villa|villas|"
    r"court|house|mansion|block [a-z0-9]+|building \d+)\s*\d*[a-z]?$",
    re.I,
)
BUSINESS_WORDS = re.compile(
    r"\b(llc|l\.l\.c|fze|fzco|trading|contracting|services?|cleaning|storage|real estate|properties|oyo|salon|"
    r"saloon|clinic|restaurant|cafe|store|shop|agency|consultants?|technical|maintenance|rent a car|pest|"
    r"general trading|est\.?|co\.)\b",
    re.I,
)
# Some categories only name a building when the name itself says what it is.
NAME_MUST_MATCH = {
    "shopping_mall": re.compile(r"\b(mall|centre|center|souq|souk|market|plaza|walk|galleria|outlet|arcade)\b", re.I),
    "college_university": re.compile(r"\b(university|college|campus|institute|academy|school)\b", re.I),
    "campus_building": re.compile(
        r"\b(university|college|campus|institute|academy|school|building|block|hall)\b", re.I
    ),
    # Clinics and polyclinics are tenants; only a hospital names its building.
    "hospital": re.compile(r"\b(hospital|medical city|healthcare city)\b", re.I),
    "government_office": re.compile(
        r"\b(municipality|authority|ministry|department|court|centre|center|building|office)\b", re.I
    ),
}
# Short-let operators list themselves as hotels inside towers they do not name.
OPERATOR_WORDS = re.compile(
    r"\b(holiday homes?|vacation|homes|stays?|rentals?|bnb|bed ?space|furnished|studios?|partition|sharing)\b", re.I
)
TRAILING_NOISE = re.compile(r"\s+(entrance|gate|parking|reception|lobby|main entrance)$", re.I)
PRIORITY = {"shopping_mall": 0, "hotel": 1, "resort": 1, "beach_resort": 1, "hospital": 2, "airport_terminal": 2}

# Kind codes shared with the frontend (lib/map-data.ts).
KIND_LABELS = {
    "v": "Villa",
    "a": "Residential building",
    "c": "Commercial building",
    "h": "Hotel",
    "m": "Mall",
    "i": "Industrial building",
    "r": "Mosque or place of worship",
    "e": "School or campus",
    "d": "Hospital or clinic",
    "t": "Transport building",
    "o": "Outbuilding",
    "u": "Building",
}
_CLASS_KIND = {
    "house": "v", "detached": "v", "terrace": "v", "semidetached_house": "v", "villa": "v", "bungalow": "v",
    "residential": "a", "apartments": "a", "dormitory": "a",
    "commercial": "c", "retail": "c", "office": "c", "supermarket": "c", "kiosk": "c",
    "hotel": "h",
    "industrial": "i", "warehouse": "i", "factory": "i", "hangar": "i", "storage_tank": "i",
    "mosque": "r", "church": "r", "temple": "r", "religious": "r",
    "school": "e", "university": "e", "college": "e", "kindergarten": "e",
    "hospital": "d",
    "train_station": "t", "transportation": "t",
    "carport": "o", "garage": "o", "garages": "o", "shed": "o", "roof": "o", "hut": "o",
}  # fmt: skip
_SUBTYPE_KIND = {
    "residential": "a", "commercial": "c", "industrial": "i", "religious": "r", "education": "e",
    "medical": "d", "transportation": "t", "outbuilding": "o", "civic": "c", "service": "c",
}  # fmt: skip
_CATEGORY_KIND = {
    "hotel": "h", "resort": "h", "beach_resort": "h", "service_apartment": "h", "shopping_mall": "m",
    "hospital": "d", "mosque": "r", "church": "r", "hindu_temple": "r", "apartment": "a", "condominium": "a",
    "airport_terminal": "t", "train_station": "t", "metro_station": "t",
}  # fmt: skip

# Realistic palettes: Dubai towers read as tinted glass; mid-rise as sand, cream and stone render;
# villas as warm cream; industrial as grey cladding. Chosen per building by a stable hash.
GLASS = ["#A9C1CF", "#B4C8D3", "#9FB7C6", "#BCCBD3", "#A6BDBD", "#C3D0D6", "#AFC2CE", "#B9C7CB"]
RENDER = ["#E8DCC4", "#EFE5D3", "#DCCBAE", "#F2ECE0", "#D9C9B0", "#E6D3B3", "#EDE3D1", "#D6C4A6"]
VILLA = ["#F1E6CF", "#EADBC0", "#F5EEE0", "#E3D2B4", "#EFE2C8", "#E8D9BD"]
INDUSTRIAL = ["#C9C9C4", "#BFC2C2", "#D3D1CB", "#B8BCBD"]
WHITE = ["#F6F3EC", "#F1EEE6"]


@dataclass
class Enrichment:
    table: pd.DataFrame  # indexed by building id
    areas: list[list[str | None]] = field(default_factory=list)  # [en, ar]
    roads: list[list[str | None]] = field(default_factory=list)  # [en, ar]
    places: dict[str, dict] = field(default_factory=dict)  # building id -> {"n": count, "top": [...]}
    stats: dict = field(default_factory=dict)


def _names(n: object) -> tuple[str | None, str | None]:
    """Overture names struct -> (English, Arabic)."""
    if not isinstance(n, dict):
        return None, None
    raw = n.get("common")
    # A map column reads as a list of (language, name) tuples; other writers give arrays of pairs.
    common = {str(pair[0]): pair[1] for pair in (list(raw) if raw is not None else []) if len(pair) == 2}
    primary = n.get("primary")
    is_ar = bool(primary and re.search(r"[؀-ۿ]", primary))
    en = common.get("en") or (None if is_ar else primary)
    ar = common.get("ar") or (primary if is_ar else None)
    return en, ar


def clean_place_name(name: str) -> str | None:
    """'SBK/Al Idreesi Building, Al Barsha 1' -> 'SBK/Al Idreesi Building'. None if it reads as a business."""
    head = re.split(r"\s*[,|–-]\s+|\s+-\s+", name.strip())[0].strip()
    head = re.sub(r"\s+(dubai|uae|u\.a\.e)\b.*$", "", head, flags=re.I).strip()
    if not head or BUSINESS_WORDS.search(head) or len(head) > 60:
        return None
    if head.islower():
        head = head.title()
    return head


def _text(v: object) -> str | None:
    return v if isinstance(v, str) and v else None


def _stable(key: str, n: int) -> int:
    return int(hashlib.blake2b(key.encode(), digest_size=4).hexdigest(), 16) % n


def kind_of(building_class: object, subtype: object, place_category: str | None) -> str:
    if place_category in _CATEGORY_KIND:
        return _CATEGORY_KIND[place_category]
    if isinstance(building_class, str) and building_class in _CLASS_KIND:
        return _CLASS_KIND[building_class]
    if isinstance(subtype, str) and subtype in _SUBTYPE_KIND:
        return _SUBTYPE_KIND[subtype]
    return "u"


def appearance(building_id: str, kind: str, height: float, facade: object) -> tuple[str, str]:
    """(colour hex, window style) for one building. Window style: g glass, s stone, '' none."""
    if isinstance(facade, str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", facade):
        return facade.upper(), ("g" if height >= 60 else "s" if height >= 12 else "")
    if kind == "r":
        return WHITE[_stable(building_id, len(WHITE))], ""
    if kind in ("i", "o"):
        return INDUSTRIAL[_stable(building_id, len(INDUSTRIAL))], ""
    if height >= 60 or (kind in ("c", "h", "m") and height >= 30):
        return GLASS[_stable(building_id, len(GLASS))], "g"
    if height >= 12:
        return RENDER[_stable(building_id, len(RENDER))], "s"
    if kind == "v" or kind == "u":
        return VILLA[_stable(building_id, len(VILLA))], ""
    return RENDER[_stable(building_id, len(RENDER))], ""


def _load_places(path: Path) -> pd.DataFrame:
    t = pq.read_table(
        path, columns=["id", "geometry", "confidence", "names", "taxonomy", "websites", "operating_status"]
    )
    p = t.to_pandas()
    p = p[p["operating_status"].isin(["open", None]) | p["operating_status"].isna()]
    en_ar = p["names"].map(_names)
    p = p.assign(
        name_en=en_ar.map(lambda x: x[0]),
        name_ar=en_ar.map(lambda x: x[1]),
        category=p["taxonomy"].map(lambda t: t.get("primary") if isinstance(t, dict) else None),
        website=p["websites"].map(lambda w: str(w[0]) if w is not None and len(w) else None),
        geom=shapely.from_wkb(p["geometry"].to_numpy()),
    )
    return p[p["name_en"].notna() | p["name_ar"].notna()].reset_index(drop=True)


def _norm(name: str) -> str:
    return re.sub(r"\b(the|tower|towers|building|bldg)\b|[^a-z0-9]+", "", name.lower())


def _building_name_candidate(row: pd.Series, area_names: set[str], official: set[str]) -> str | None:
    if pd.isna(row.confidence) or row.confidence < MIN_CONFIDENCE or not isinstance(row.name_en, str):
        return None
    cleaned = clean_place_name(row.name_en)
    if not cleaned:
        return None
    cleaned = TRAILING_NOISE.sub("", cleaned).strip()
    if not cleaned or cleaned.lower() in area_names:  # a community name is not a building name
        return None
    if len(cleaned.split()) < 2 or OPERATOR_WORDS.search(cleaned):
        return None
    if _norm(cleaned) in official:  # names a famous building elsewhere ("Burj Khalifa Tower" on a neighbour)
        return None
    must = NAME_MUST_MATCH.get(row.category)
    if must is not None and not must.search(cleaned):
        return None
    if row.category in BUILDING_CATEGORIES:
        return cleaned
    if row.category in NAME_CATEGORIES and BUILDING_NAME.search(cleaned):
        return cleaned
    return None


def enrich(
    buildings: pd.DataFrame,
    places_path: Path | None,
    areas_path: Path | None,
    roads_path: Path | None,
) -> Enrichment:
    """`buildings` needs source_record_id, geometry_wkb, centroid_lon/lat, render_height_m,
    building_class, subtype and name_en; facade_color is optional."""
    ids = buildings["source_record_id"].to_numpy()
    polys = shapely.from_wkb(buildings["geometry_wkb"].to_numpy())
    centroids = shapely.points(buildings["centroid_lon"].to_numpy(), buildings["centroid_lat"].to_numpy())
    tree = shapely.STRtree(polys)
    n = len(buildings)
    place_name = np.full(n, None, dtype=object)
    place_name_ar = np.full(n, None, dtype=object)
    place_cat = np.full(n, None, dtype=object)
    places_out: dict[str, dict] = {}
    stats: dict = {}

    area_names: set[str] = set()
    if areas_path is not None:
        for n_ in pq.read_table(areas_path, columns=["names"]).column("names").to_pylist():
            for v in _names(n_):
                if v:
                    area_names.add(v.lower())
    if places_path is not None:
        p = _load_places(places_path)
        inside_p, inside_b = tree.query(p["geom"].to_numpy(), predicate="within")
        owner = np.full(len(p), -1)
        owner[inside_p] = inside_b  # a point within overlapping footprints: last one wins
        # Places not inside any footprint: nearest building within ~20 m.
        loose = np.flatnonzero(owner < 0)
        if len(loose):
            near_p, near_b = tree.query_nearest(p["geom"].to_numpy()[loose], max_distance=NEAR_PLACE_DEG)
            owner[loose[near_p]] = near_b
        p = p.assign(owner=owner)
        p = p[p["owner"] >= 0]
        official = {_norm(v) for v in buildings["name_en"].dropna()}
        official.discard("")
        p = p.assign(candidate=p.apply(_building_name_candidate, axis=1, args=(area_names, official)))
        stats["places_assigned"] = int(len(p))
        for b, group in p.groupby("owner"):
            group = group.sort_values("confidence", ascending=False)
            places_out[str(ids[b])] = {
                "n": int(len(group)),
                "top": [
                    [_text(r.name_en) or _text(r.name_ar), _text(r.category), _text(r.website)]
                    for r in group.head(MAX_PLACES_LISTED).itertuples()
                ],
            }
            cands = group[group["candidate"].notna()]
            if len(cands):
                cands = cands.assign(prio=cands["category"].map(lambda c: PRIORITY.get(c, 5)))
                best = cands.sort_values(["prio", "confidence"], ascending=[True, False]).iloc[0]
                place_name[b] = best.candidate
                place_name_ar[b] = _text(best.name_ar)
                place_cat[b] = best.category
        stats["buildings_named_from_places"] = int(pd.notna(place_name).sum())

    area_idx = np.full(n, -1)
    areas: list[list[str | None]] = []
    if areas_path is not None:
        d = pq.read_table(areas_path, columns=["names", "subtype", "geometry", "is_land"]).to_pandas()
        d = d[d["subtype"].isin(["microhood", "neighborhood", "macrohood"])].reset_index(drop=True)
        geoms = shapely.from_wkb(d["geometry"].to_numpy())
        area_of = shapely.area(geoms)
        names = d["names"].map(_names)
        areas = [[en, ar] for en, ar in names]
        a_tree = shapely.STRtree(geoms)
        cb, ca = a_tree.query(centroids, predicate="within")
        best = pd.DataFrame({"b": cb, "a": ca, "size": area_of[ca]}).sort_values("size").drop_duplicates("b")
        area_idx[best["b"].to_numpy()] = best["a"].to_numpy()
        stats["buildings_with_area"] = int((area_idx >= 0).sum())

    road_idx = np.full(n, -1)
    roads: list[list[str | None]] = []
    if roads_path is not None:
        s = pq.read_table(roads_path, columns=["names", "class", "geometry"]).to_pandas()
        s = s[s["names"].notna() & ~s["class"].isin(["footway", "steps", "path", "cycleway", "track"])].reset_index(
            drop=True
        )
        names = s["names"].map(_names)
        keys = names.map(lambda x: x[0] or x[1])
        uniq = {k: i for i, k in enumerate(dict.fromkeys(keys))}
        en_for: dict[str, list] = {}
        for k, (en, ar) in zip(keys, names, strict=True):
            en_for.setdefault(k, [en, ar])
        roads = [en_for[k] for k in uniq]
        seg_road = keys.map(uniq).to_numpy()
        r_tree = shapely.STRtree(shapely.from_wkb(s["geometry"].to_numpy()))
        rb, rs = r_tree.query_nearest(centroids, max_distance=NEAR_ROAD_DEG, all_matches=False)
        road_idx[rb] = seg_road[rs]
        stats["buildings_with_street"] = int((road_idx >= 0).sum())

    facade = buildings["facade_color"].to_numpy() if "facade_color" in buildings else np.full(n, None, dtype=object)
    kinds = [
        kind_of(c, st, pc)
        for c, st, pc in zip(
            buildings["building_class"].to_numpy(), buildings["subtype"].to_numpy(), place_cat, strict=True
        )
    ]
    looks = [
        appearance(str(i), k, float(h), fc)
        for i, k, h, fc in zip(ids, kinds, buildings["render_height_m"].to_numpy(), facade, strict=True)
    ]
    table = pd.DataFrame(
        {
            "place_name": place_name,
            "place_name_ar": place_name_ar,
            "place_category": place_cat,
            "area": area_idx,
            "road": road_idx,
            "kind": kinds,
            "colour": [c for c, _ in looks],
            "windows": [w for _, w in looks],
        },
        index=pd.Index(ids, name="source_record_id"),
    )
    has_official = buildings["name_en"].notna().to_numpy()
    stats["buildings"] = n
    stats["named_in_overture"] = int(has_official.sum())
    stats["named_total"] = int((has_official | pd.notna(place_name)).sum())
    return Enrichment(table=table, areas=areas, roads=roads, places=places_out, stats=stats)
