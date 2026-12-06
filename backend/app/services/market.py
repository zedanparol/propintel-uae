"""Market analytics computed from the imported DLD records (file-backed until the database
loader exists).

Rules:
- Only market sales (trans_group "Sales") count as sale prices; mortgages and gifts never do.
- Rows flagged as outliers or conflicting duplicates are excluded from statistics and
  counted separately, so every figure says how many rows it left out.
- A statistic needs at least `min_sample_size` rows; below that it is returned as missing
  with the reason, never as a number from a handful of deals.
- Every figure carries its period, sample size, dataset version and evidence kind.
- With no imported data the response says so ("unavailable") instead of inventing figures.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import pandas as pd

from app.core.config import get_settings
from app.maps.link_records import latest_cleaned
from app.schemas.common import Figure, Provenance

SALES_COLUMNS = [
    "transaction_date",
    "trans_group",
    "area_name",
    "master_project",
    "property_type",
    "property_sub_type",
    "bedrooms",
    "amount_aed",
    "size_sqft",
    "price_per_sqft",
    "is_market_sale",
    "is_outlier",
    "registration_type",
]
RENT_COLUMNS = [
    "start_date",
    "area_name",
    "master_project",
    "property_type",
    "property_sub_type",
    "bedrooms",
    "annual_amount_aed",
    "is_multi_unit",
    "is_outlier",
]
SALES_SOURCE = "DLD transactions (market sales)"
RENTS_SOURCE = "DLD rental contracts (Ejari)"


@dataclass
class Dataset:
    frame: pd.DataFrame
    version: str
    excluded: int  # rows left out of statistics (flagged)


def _version(path: Path) -> str:
    manifest = json.loads(path.with_name("manifest.json").read_text(encoding="utf-8"))
    return manifest["version_label"]


@lru_cache(maxsize=4)
def _read(path: str, mtime: float, columns: tuple[str, ...]) -> pd.DataFrame:  # mtime: part of the cache key
    return pd.read_parquet(path, columns=[c for c in columns if c in _schema(path)])


def _schema(path: str) -> set[str]:
    import pyarrow.parquet as pq

    return set(pq.read_schema(path).names)


def sales() -> Dataset | None:
    path = latest_cleaned(Path(get_settings().data_dir), "sales")
    if path is None:
        return None
    df = _read(str(path), path.stat().st_mtime, tuple(SALES_COLUMNS))
    market = df[df["is_market_sale"].fillna(False).astype(bool)]
    flagged = market["is_outlier"].fillna(False).astype(bool)
    return Dataset(market[~flagged], _version(path), int(flagged.sum()))


def rents() -> Dataset | None:
    path = latest_cleaned(Path(get_settings().data_dir), "rents")
    if path is None:
        return None
    df = _read(str(path), path.stat().st_mtime, tuple(RENT_COLUMNS))
    single = df[~df["is_multi_unit"].fillna(False).astype(bool)]
    flagged = single["is_outlier"].fillna(False).astype(bool)
    return Dataset(single[~flagged], _version(path), int(flagged.sum()))


def _period(dates: pd.Series) -> tuple:
    return (dates.min().date(), dates.max().date()) if len(dates) else (None, None)


def _prov(ds: Dataset, source: str, dates: pd.Series, n: int) -> Provenance:
    start, end = _period(dates)
    return Provenance(source=source, dataset_version=ds.version, period_start=start, period_end=end, sample_size=n)


def _median_figure(label: str, values: pd.Series, unit: str, ds: Dataset, source: str, dates: pd.Series) -> Figure:
    n = int(values.notna().sum())
    minimum = get_settings().min_sample_size
    if n < minimum:
        return Figure(
            label=label,
            value=None,
            unit=unit,
            kind="record",
            provenance=_prov(ds, source, dates, n),
            note=f"Not shown: {n} records, fewer than the minimum of {minimum}.",
        )
    return Figure(
        label=label,
        value=round(float(values.median()), 2),
        unit=unit,
        kind="record",
        provenance=_prov(ds, source, dates, n),
    )


def _window(df: pd.DataFrame, date_col: str, months: int | None) -> pd.DataFrame:
    if not months or df.empty:  # None or 0: all history
        return df
    cutoff = df[date_col].max() - pd.DateOffset(months=months)
    return df[df[date_col] > cutoff]


def unavailable(what: str) -> dict:
    return {
        "status": "unavailable",
        "message": f"No {what} imported yet. Import the Dubai Data files (data/inbox, then ingest-inbox).",
        "figures": [],
    }


def overview(months: int | None = 12) -> dict:
    s = sales()
    if s is None:
        return unavailable("DLD transactions")
    df = _window(s.frame, "transaction_date", months)
    dates = df["transaction_date"]
    figures = [
        Figure(
            label="Recorded market sales",
            value=float(len(df)),
            unit="count",
            kind="record",
            provenance=_prov(s, SALES_SOURCE, dates, len(df)),
            note=f"{s.excluded:,} flagged rows (outliers, conflicting duplicates) are left out of all statistics.",
        ),
        Figure(
            label="Total value of market sales",
            value=round(float(df["amount_aed"].sum()), 2),
            unit="AED",
            kind="record",
            provenance=_prov(s, SALES_SOURCE, dates, len(df)),
        ),
        _median_figure("Median sale price", df["amount_aed"], "AED", s, SALES_SOURCE, dates),
        _median_figure("Median price per sq ft", df["price_per_sqft"], "AED/sqft", s, SALES_SOURCE, dates),
    ]
    r = rents()
    if r is not None:
        rdf = _window(r.frame, "start_date", months)
        figures.append(
            Figure(
                label="Registered rental contracts (single units)",
                value=float(len(rdf)),
                unit="count",
                kind="record",
                provenance=_prov(r, RENTS_SOURCE, rdf["start_date"], len(rdf)),
            )
        )
        figures.append(
            _median_figure("Median annual rent", rdf["annual_amount_aed"], "AED", r, RENTS_SOURCE, rdf["start_date"])
        )
        figures.append(gross_yield(df, rdf, s, r))
    start, end = _period(dates)
    return {
        "status": "ok",
        "period": {"start": start, "end": end, "months": months},
        "figures": figures,
        "rents_status": "ok" if r is not None else "unavailable",
    }


SEGMENT = ["area_name", "property_type", "property_sub_type", "bedrooms"]


def segment_yields(sales_df: pd.DataFrame, rents_df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(all segments with both sales and rents, the usable ones with a `yield_pct` column).
    A segment is community, type, sub-type and bedrooms; usable means at least the minimum
    sample of both sales and rental contracts in the same window."""
    minimum = get_settings().min_sample_size
    sale = sales_df.groupby(SEGMENT, dropna=False)["amount_aed"].agg(["median", "count"])
    rent = rents_df.groupby(SEGMENT, dropna=False)["annual_amount_aed"].agg(["median", "count"])
    both = sale.add_suffix("_sale").join(rent.add_suffix("_rent"), how="inner")
    usable = both[(both["count_sale"] >= minimum) & (both["count_rent"] >= minimum)]
    usable = usable.assign(yield_pct=usable["median_rent"] / usable["median_sale"] * 100)
    return both, usable


def gross_yield(sales_df: pd.DataFrame, rents_df: pd.DataFrame, s: Dataset, r: Dataset) -> Figure:
    """Median of segment gross yields, where each segment (community, type, sub-type,
    bedrooms) has enough sales AND rents in the same window: median annual rent / median
    price x 100. Segments without enough of both are left out, and counted."""
    minimum = get_settings().min_sample_size
    both, usable = segment_yields(sales_df, rents_df)
    yields = usable["yield_pct"]
    note = (
        f"Median over {len(usable)} segments (community, type, sub-type, bedrooms) with at least {minimum} sales "
        f"and {minimum} rental contracts in the same window; {len(both) - len(usable)} segments had too few."
    )
    return Figure(
        label="Gross rental yield (typical segment)",
        value=round(float(yields.median()), 2) if len(yields) else None,
        unit="%",
        kind="calculated",
        formula="median annual rent / median sale price x 100, per segment; median across segments",
        provenance=Provenance(
            source=f"{SALES_SOURCE}; {RENTS_SOURCE}",
            dataset_version=f"{s.version}; {r.version}",
            sample_size=int(usable["count_sale"].sum() + usable["count_rent"].sum()) if len(usable) else 0,
        ),
        note=note if len(yields) else "Not shown: no segment had enough sales and rental contracts. " + note,
    )


def communities(months: int | None = 12, limit: int = 50) -> dict:
    s = sales()
    if s is None:
        return unavailable("DLD transactions")
    df = _window(s.frame, "transaction_date", months)
    minimum = get_settings().min_sample_size
    g = df.groupby("area_name").agg(
        sales=("amount_aed", "size"),
        median_price=("amount_aed", "median"),
        median_ppsf=("price_per_sqft", "median"),
        first=("transaction_date", "min"),
        last=("transaction_date", "max"),
    )
    g = g.sort_values("sales", ascending=False).head(limit)
    # Gross yield per community: median of its usable segment yields (calculated, not a record).
    r = rents()
    by_area: dict[str, tuple[float, int, int]] = {}
    if r is not None:
        rdf = _window(r.frame, "start_date", months)
        contracts = rdf.groupby("area_name").size()
        _, usable = segment_yields(df, rdf)
        if len(usable):
            per = usable.reset_index().groupby("area_name")["yield_pct"].agg(["median", "count"])
            for area, row in per.iterrows():
                by_area[str(area)] = (round(float(row["median"]), 2), int(row["count"]), int(contracts.get(area, 0)))
        for area, n in contracts.items():
            by_area.setdefault(str(area), (None, 0, int(n)))  # type: ignore[arg-type]
    rows = []
    for name, row in g.iterrows():
        enough = row["sales"] >= minimum
        rows.append(
            {
                "community": name,
                "sales": int(row["sales"]),
                "median_price_aed": round(float(row["median_price"]), 2) if enough else None,
                "median_price_per_sqft": round(float(row["median_ppsf"]), 2)
                if enough and pd.notna(row["median_ppsf"])
                else None,
                "period": {"start": row["first"].date(), "end": row["last"].date()},
                "note": None if enough else f"Fewer than {minimum} sales: medians not shown.",
                "gross_yield_pct": by_area.get(str(name), (None, 0, 0))[0],
                "yield_segments": by_area.get(str(name), (None, 0, 0))[1],
                "rent_contracts": by_area.get(str(name), (None, 0, 0))[2] if r is not None else None,
            }
        )
    start, end = _period(df["transaction_date"])
    return {
        "status": "ok",
        "kind": "record",
        "source": SALES_SOURCE,
        "dataset_version": s.version,
        "period": {"start": start, "end": end, "months": months},
        "min_sample_size": minimum,
        "rents_status": "ok" if r is not None else "unavailable",
        "yield": {
            "kind": "calculated",
            "formula": "median annual rent / median sale price x 100 per segment (type, sub-type, bedrooms); "
            "median across the community's segments with enough sales and rents",
        },
        "communities": rows,
    }


def trends(freq: str = "Q", community: str | None = None, property_type: str | None = None) -> dict:
    s = sales()
    if s is None:
        return unavailable("DLD transactions")
    df = s.frame
    if community:
        df = df[df["area_name"].str.casefold() == community.casefold()]
    if property_type:
        df = df[df["property_type"].str.casefold() == property_type.casefold()]
    minimum = get_settings().min_sample_size
    period = df["transaction_date"].dt.to_period("Q" if freq == "Q" else "M")
    g = df.groupby(period).agg(sales=("amount_aed", "size"), median_ppsf=("price_per_sqft", "median"))
    points = [
        {
            "period": str(p),
            "sales": int(row["sales"]),
            "median_price_per_sqft": round(float(row["median_ppsf"]), 2)
            if row["sales"] >= minimum and pd.notna(row["median_ppsf"])
            else None,
            "note": None if row["sales"] >= minimum else "too few sales",
        }
        for p, row in g.iterrows()
    ]
    return {
        "status": "ok",
        "kind": "record",
        "source": SALES_SOURCE,
        "dataset_version": s.version,
        "frequency": "quarter" if freq == "Q" else "month",
        "filters": {"community": community, "property_type": property_type},
        "min_sample_size": minimum,
        "points": points,
    }
