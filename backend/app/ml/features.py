"""Features for the valuation model, built so a transaction never sees its own month or the future.

History features (community and project medians, counts) use only sales in the
`HISTORY_MONTHS` months BEFORE the transaction's month. The same tables, built from all
data up to the model's training end, are stored with the model and used at prediction
time, so training and prediction see history the same way.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

HISTORY_MONTHS = 12
MIN_HISTORY = 10  # fewer prior sales than this and the history value is treated as unknown
CATEGORICAL = ["property_type", "property_sub_type", "registration_type"]
NUMERIC = [
    "log_size_sqft",
    "bedrooms_filled",
    "is_studio",
    "bedrooms_missing",
    "month_index",
    "month_of_year",
    "log_community_prior_median",
    "community_prior_count",
    "community_history_known",
    "log_project_prior_median",
    "project_history_known",
    "has_parking_num",
]
FEATURES = NUMERIC + CATEGORICAL
TARGET = "log_price_per_sqft"


def month_number(dates: pd.Series) -> pd.Series:
    return dates.dt.year * 12 + dates.dt.month - 1


def prior_stats(keys: pd.Series, months: pd.Series, values: pd.Series, window: int = HISTORY_MONTHS) -> pd.DataFrame:
    """For each row: median and count of `values` with the same key in months [m - window, m - 1]."""
    frame = pd.DataFrame({"key": keys.to_numpy(), "m": months.to_numpy(), "v": values.to_numpy()}, index=keys.index)
    out_median = pd.Series(np.nan, index=frame.index)
    out_count = pd.Series(0, index=frame.index, dtype="int64")
    for _, g in frame[frame["key"].notna()].groupby("key", sort=False):
        order = g.sort_values("m")
        m_sorted = order["m"].to_numpy()
        v_sorted = order["v"].to_numpy()
        for month in np.unique(m_sorted):
            lo = np.searchsorted(m_sorted, month - window, side="left")
            hi = np.searchsorted(m_sorted, month, side="left")  # strictly before this month
            prior = v_sorted[lo:hi]
            prior = prior[~np.isnan(prior)]
            rows = order.index[m_sorted == month]
            out_count.loc[rows] = len(prior)
            if len(prior):
                out_median.loc[rows] = float(np.median(prior))
    return pd.DataFrame({"median": out_median, "count": out_count})


@dataclass
class HistoryTables:
    """Medians and counts over the last HISTORY_MONTHS months of the training data, for prediction."""

    as_of_month: int
    community: pd.DataFrame  # index area_name: median, count
    project: pd.DataFrame  # index project_number: median, count
    segment_counts: pd.DataFrame  # comparable counts (24 months) by area, type, bedrooms

    @classmethod
    def build(cls, sales: pd.DataFrame) -> HistoryTables:
        month = month_number(sales["transaction_date"])
        end = int(month.max())
        recent = sales[month > end - HISTORY_MONTHS]
        two_years = sales[month > end - 24]
        community = recent.groupby("area_name")["price_per_sqft"].agg(["median", "count"])
        project = (
            recent.dropna(subset=["project_number"])
            .groupby("project_number")["price_per_sqft"]
            .agg(["median", "count"])
            if "project_number" in recent
            else pd.DataFrame(columns=["median", "count"])
        )
        segment = two_years.groupby(["area_name", "property_type", "bedrooms"], dropna=False).size().rename("count")
        return cls(end + 1, community, project, segment.to_frame())


def base_columns(df: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame(index=df.index)
    out["log_size_sqft"] = np.log(df["size_sqft"].astype("float64"))
    beds = pd.to_numeric(df.get("bedrooms"), errors="coerce")
    out["bedrooms_missing"] = beds.isna().astype(int)
    out["bedrooms_filled"] = beds.fillna(-1)
    out["is_studio"] = beds.eq(0).astype(int)
    month = month_number(df["transaction_date"])
    out["month_index"] = month - 2000 * 12
    out["month_of_year"] = df["transaction_date"].dt.month
    parking = df.get("has_parking")
    out["has_parking_num"] = (
        parking.map({True: 1.0, False: 0.0}).astype("float64").fillna(-1) if parking is not None else -1.0
    )
    for col in CATEGORICAL:
        out[col] = df[col].astype("string").fillna("unknown") if col in df else "unknown"
    return out


def training_frame(sales: pd.DataFrame) -> pd.DataFrame:
    """Features and target for market sales of units and villas with a usable price per sq ft."""
    df = sales[sales["price_per_sqft"].notna() & (sales["price_per_sqft"] > 0) & sales["size_sqft"].gt(0)].sort_values(
        "transaction_date"
    )
    out = base_columns(df)
    month = month_number(df["transaction_date"])
    community = prior_stats(df["area_name"], month, df["price_per_sqft"])
    out["community_prior_count"] = community["count"]
    known = community["count"] >= MIN_HISTORY
    out["community_history_known"] = known.astype(int)
    out["log_community_prior_median"] = np.log(community["median"].where(known)).fillna(0.0)
    if "project_number" in df:
        project = prior_stats(df["project_number"], month, df["price_per_sqft"])
        pknown = project["count"] >= MIN_HISTORY
        out["project_history_known"] = pknown.astype(int)
        out["log_project_prior_median"] = np.log(project["median"].where(pknown)).fillna(0.0)
    else:
        out["project_history_known"] = 0
        out["log_project_prior_median"] = 0.0
    out[TARGET] = np.log(df["price_per_sqft"].astype("float64"))
    out["transaction_date"] = df["transaction_date"]
    out["area_name"] = df["area_name"]
    out["amount_aed"] = df["amount_aed"]
    out["size_sqft"] = df["size_sqft"]
    return out


def prediction_frame(request: dict, history: HistoryTables, when: pd.Timestamp) -> pd.DataFrame:
    """One row of features for a prediction request, using the stored history tables."""
    df = pd.DataFrame([{**request, "transaction_date": when}])
    df["transaction_date"] = pd.to_datetime(df["transaction_date"])
    out = base_columns(df)
    c = history.community["median"].get(request.get("area_name"))
    c_count = int(history.community["count"].get(request.get("area_name"), 0))
    known = c is not None and c_count >= MIN_HISTORY
    out["community_prior_count"] = c_count
    out["community_history_known"] = int(known)
    out["log_community_prior_median"] = float(np.log(c)) if known else 0.0
    p = history.project["median"].get(request.get("project_number")) if len(history.project) else None
    p_count = int(history.project["count"].get(request.get("project_number"), 0)) if len(history.project) else 0
    pknown = p is not None and p_count >= MIN_HISTORY
    out["project_history_known"] = int(pknown)
    out["log_project_prior_median"] = float(np.log(p)) if pknown else 0.0
    return out
