"""Valuation predictions from the active trained model.

The active model is the newest non-demo model in the model folder. Without one, the
service says the valuation model is unavailable rather than producing a number. A
prediction is refused when the property's segment has fewer than `min_comparables`
recent sales, and an interval is shown only when the model's measured hold-out coverage
justified it.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from app.core.config import get_settings
from app.core.errors import InsufficientDataError, ServiceUnavailableError
from app.ml.features import CATEGORICAL, FEATURES, HistoryTables, prediction_frame
from app.schemas.common import DISCLAIMER, Figure, Provenance

SQFT_PER_SQM = 10.763910416709722
FACTOR_LABELS = {
    "log_size_sqft": "Size",
    "bedrooms_filled": "Bedrooms",
    "is_studio": "Studio",
    "bedrooms_missing": "Bedrooms unknown",
    "month_index": "Date (market level over time)",
    "month_of_year": "Month of year",
    "log_community_prior_median": "Community median price, past 12 months",
    "community_prior_count": "Community sales volume, past 12 months",
    "community_history_known": "Community has enough recent sales",
    "log_project_prior_median": "Project median price, past 12 months",
    "project_history_known": "Project has enough recent sales",
    "has_parking_num": "Parking",
    "property_type": "Property type",
    "property_sub_type": "Property sub-type",
    "registration_type": "Off-plan or ready",
}


@dataclass
class LoadedModel:
    version: str
    model: object
    history: HistoryTables
    metadata: dict


@lru_cache(maxsize=2)
def _load(path: str) -> LoadedModel:
    p = Path(path)
    metadata = json.loads((p / "metadata.json").read_text(encoding="utf-8"))
    return LoadedModel(
        metadata["version"], joblib.load(p / "model.joblib"), joblib.load(p / "history.joblib"), metadata
    )


def active_model(allow_demo: bool = False) -> LoadedModel | None:
    root = Path(get_settings().model_dir)
    if not root.exists():
        return None
    for d in sorted((d for d in root.iterdir() if (d / "metadata.json").exists()), reverse=True):
        meta = json.loads((d / "metadata.json").read_text(encoding="utf-8"))
        if allow_demo or not meta.get("is_demo"):
            return _load(str(d))
    return None


def _factors(loaded: LoadedModel, x: pd.DataFrame) -> list[dict]:
    """Top contributions in plain words, as the effect on price per sq ft."""
    pipe = loaded.model
    pre, est = pipe.named_steps["pre"], pipe.named_steps["model"]
    xt = pre.transform(x[FEATURES])
    xt = xt.toarray() if hasattr(xt, "toarray") else np.asarray(xt)
    names = list(pre.get_feature_names_out())
    if hasattr(est, "feature_importances_"):
        import shap

        contrib = shap.TreeExplainer(est).shap_values(xt)[0]
    else:  # linear model: coefficient x (scaled) value
        contrib = np.asarray(est.coef_) * xt[0]
    grouped: dict[str, float] = {}
    for name, c in zip(names, contrib, strict=True):
        base = name.split("__", 1)[1]
        original = next((cat for cat in CATEGORICAL if base.startswith(cat + "_")), base)
        grouped[original] = grouped.get(original, 0.0) + float(c)
    top = sorted(grouped.items(), key=lambda kv: abs(kv[1]), reverse=True)[:5]
    return [
        {
            "factor": FACTOR_LABELS.get(k, k),
            "effect_pct": round((np.exp(v) - 1) * 100, 1),
            "direction": "raises" if v > 0 else "lowers",
        }
        for k, v in top
    ]


def predict(request: dict, allow_demo: bool = False) -> dict:
    loaded = active_model(allow_demo)
    if loaded is None:
        raise ServiceUnavailableError(
            "No valuation model is trained yet. It needs the imported DLD transactions (Dubai Data), then "
            "python -m app.ml.train."
        )
    s = get_settings()
    size_sqft = request.get("size_sqft") or (request.get("size_sqm") or 0) * SQFT_PER_SQM
    if not size_sqft or size_sqft <= 0:
        raise InsufficientDataError("A positive property size is needed.")
    req = {
        "area_name": request["community"],
        "property_type": request["property_type"],
        "property_sub_type": request.get("property_sub_type"),
        "bedrooms": request.get("bedrooms"),
        "size_sqft": size_sqft,
        "registration_type": request.get("registration_type"),
        "has_parking": request.get("has_parking"),
        "project_number": request.get("project_number"),
    }
    counts = loaded.history.segment_counts["count"]
    key = (req["area_name"], req["property_type"], req["bedrooms"])
    comparables = int(counts.get(key, 0))
    if comparables < s.min_comparables:
        raise InsufficientDataError(
            f"Not enough comparable sales to judge: {comparables} sales of this type and bedroom count in "
            f"{req['area_name']} in the 24 months before the model's data ends (minimum {s.min_comparables}).",
            details={"comparable_sales": comparables, "minimum": s.min_comparables},
        )
    when = pd.Timestamp(year=loaded.history.as_of_month // 12, month=loaded.history.as_of_month % 12 + 1, day=1)
    x = prediction_frame(req, loaded.history, when)
    log_ppsf = float(loaded.model.predict(x[FEATURES])[0])
    ppsf = float(np.exp(log_ppsf))
    value = ppsf * size_sqft
    interval_meta = loaded.metadata["interval"]
    interval = None
    if interval_meta["justified"]:
        q = interval_meta["quantiles_log"].get(req["property_type"], interval_meta["pooled_log"])
        interval = {
            "level": interval_meta["level"],
            "value_low_aed": round(float(np.exp(log_ppsf - q)) * size_sqft, -3),
            "value_high_aed": round(float(np.exp(log_ppsf + q)) * size_sqft, -3),
            "measured_holdout_coverage": interval_meta["holdout_coverage"],
        }
    half_width = (np.exp(interval_meta["pooled_log"]) - 1) if interval else None
    if interval and comparables >= s.min_sample_size and half_width <= 0.15:
        reliability = "high"
    elif comparables >= s.min_sample_size or (interval and half_width <= 0.25):
        reliability = "medium"
    else:
        reliability = "low"
    period = loaded.metadata["periods"]["data"]
    prov = Provenance(
        source=f"PropIntel valuation model {loaded.version} ({loaded.metadata['algorithm']})",
        dataset_version="; ".join(loaded.metadata["dataset_versions"]),
        period_start=period[0],
        period_end=period[1],
        sample_size=comparables,
        is_demo=bool(loaded.metadata.get("is_demo")),
    )
    return {
        "estimated_value": Figure(
            label="Estimated value", value=round(value, -3), unit="AED", kind="estimate", provenance=prov
        ),
        "estimated_price_per_sqft": Figure(
            label="Estimated price per sq ft", value=round(ppsf, 0), unit="AED/sqft", kind="estimate", provenance=prov
        ),
        "interval": interval,
        "interval_note": None
        if interval
        else "No interval: the model's measured hold-out coverage was not close enough to its target.",
        "model_version": loaded.version,
        "is_demo_model": bool(loaded.metadata.get("is_demo")),
        "reliability": reliability,
        "comparable_sales": comparables,
        "main_factors": _factors(loaded, x),
        "as_of": str(when.date()),
        "disclaimer": DISCLAIMER + " This is a model estimate, not an official valuation.",
    }
