"""Train and evaluate the valuation model on imported DLD market sales.

Models compared (as the brief requires): Linear Regression baseline, Random Forest,
XGBoost. Selection uses the mean MAE (price per sq ft) of quarterly time folds. The chosen
model is then fit on data before the calibration window, conformal intervals are
calibrated on that window, and every figure in the report comes from the hold-out (the
last months, never seen during selection). The deployed model is exactly the evaluated
model, so the reported metrics describe what users get.

Artifacts go to <model_dir>/<version>/: model.joblib, history.joblib, metadata.json,
model-card.md. A model trained on synthetic test data is marked is_demo and is never
picked as the active model.

Usage: python -m app.ml.train            (latest imported sales)
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from xgboost import XGBRegressor

from app.core.config import get_settings
from app.maps.link_records import latest_cleaned
from app.ml.features import CATEGORICAL, FEATURES, NUMERIC, TARGET, HistoryTables, training_frame
from app.ml.validation import Conformal, holdout_split, metrics, quarterly_folds

MIN_ROWS = 2_000
MIN_MONTHS = 24
SEGMENT_COLUMN = "property_type"


class NotEnoughData(ValueError):
    pass


def candidates() -> dict:
    def pre(scale: bool) -> ColumnTransformer:
        return ColumnTransformer(
            [
                ("cat", OneHotEncoder(handle_unknown="ignore", min_frequency=20), CATEGORICAL),
                ("num", StandardScaler() if scale else "passthrough", NUMERIC),
            ]
        )

    return {
        "linear_regression": Pipeline([("pre", pre(True)), ("model", LinearRegression())]),
        "random_forest": Pipeline(
            [
                ("pre", pre(False)),
                ("model", RandomForestRegressor(n_estimators=200, min_samples_leaf=5, n_jobs=-1, random_state=0)),
            ]
        ),
        "xgboost": Pipeline(
            [
                ("pre", pre(False)),
                (
                    "model",
                    XGBRegressor(
                        n_estimators=500,
                        learning_rate=0.05,
                        max_depth=7,
                        subsample=0.8,
                        colsample_bytree=0.8,
                        tree_method="hist",
                        n_jobs=-1,
                        random_state=0,
                    ),
                ),
            ]
        ),
    }


def _evaluate(model: Pipeline, frame: pd.DataFrame, idx: np.ndarray) -> dict:
    part = frame.iloc[idx]
    pred = np.exp(model.predict(part[FEATURES]))
    return metrics(np.exp(part[TARGET].to_numpy()), pred, part["size_sqft"].to_numpy(dtype="float64"))


def train(
    sales: pd.DataFrame,
    *,
    dataset_versions: list[str],
    model_dir: Path,
    is_demo: bool = False,
    max_rows: int | None = 1_500_000,
) -> dict:
    sales = sales[sales["is_market_sale"].fillna(False).astype(bool) & ~sales["is_outlier"].fillna(False).astype(bool)]
    sales = sales[sales["property_type"].isin(["Unit", "Villa"])]
    frame = training_frame(sales).reset_index(drop=True)
    months = (frame["transaction_date"].max() - frame["transaction_date"].min()).days / 30.44
    if len(frame) < MIN_ROWS or months < MIN_MONTHS:
        raise NotEnoughData(
            f"Training needs at least {MIN_ROWS:,} usable market sales over {MIN_MONTHS} months; "
            f"found {len(frame):,} over {months:.0f} months."
        )
    if max_rows and len(frame) > max_rows:  # keep the most recent rows: the market that predictions face
        frame = frame.iloc[-max_rows:].reset_index(drop=True)

    folds = quarterly_folds(frame["transaction_date"])
    fold_scores: dict[str, list[dict]] = {}
    for name, model in candidates().items():
        scores = []
        for train_idx, test_idx in folds:
            model.fit(frame.iloc[train_idx][FEATURES], frame.iloc[train_idx][TARGET])
            m = _evaluate(model, frame, test_idx)
            scores.append({"test_quarter": str(frame["transaction_date"].iloc[test_idx[0]].to_period("Q")), **m})
        fold_scores[name] = scores
    mean_mae = {
        name: float(np.mean([s["price_per_sqft"]["mae"] for s in scores])) if scores else float("inf")
        for name, scores in fold_scores.items()
    }
    chosen = min(mean_mae, key=mean_mae.get)

    train_idx, cal_idx, hold_idx = holdout_split(frame["transaction_date"])
    holdout = {}
    fitted = {}
    for name, model in candidates().items():
        model.fit(frame.iloc[train_idx][FEATURES], frame.iloc[train_idx][TARGET])
        fitted[name] = model
        holdout[name] = _evaluate(model, frame, hold_idx)
    model = fitted[chosen]
    cal = frame.iloc[cal_idx]
    cal_resid = cal[TARGET].to_numpy() - model.predict(cal[FEATURES])
    conformal = Conformal.fit(cal_resid, cal[SEGMENT_COLUMN].astype(str).to_numpy())
    hold = frame.iloc[hold_idx]
    hold_resid = hold[TARGET].to_numpy() - model.predict(hold[FEATURES])
    conformal.check(hold_resid, hold[SEGMENT_COLUMN].astype(str).to_numpy())

    history = HistoryTables.build(sales[sales["transaction_date"] <= frame["transaction_date"].iloc[train_idx].max()])
    stamp = datetime.now(UTC)
    digest = hashlib.sha256("|".join(sorted(dataset_versions)).encode()).hexdigest()[:8]
    version = f"valuation-{stamp:%Y%m%d%H%M}-{digest}" + ("-demo" if is_demo else "")
    out = Path(model_dir) / version
    out.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, out / "model.joblib")
    joblib.dump(history, out / "history.joblib")
    dates = frame["transaction_date"]
    metadata = {
        "version": version,
        "is_demo": is_demo,
        "trained_at": stamp.isoformat(timespec="seconds"),
        "algorithm": chosen,
        "target": "log(price per sq ft), market sales of units and villas",
        "features": FEATURES,
        "dataset_versions": dataset_versions,
        "rows": len(frame),
        "periods": {
            "data": [str(dates.min().date()), str(dates.max().date())],
            "train": [str(dates.iloc[train_idx].min().date()), str(dates.iloc[train_idx].max().date())],
            "calibration": [str(cal["transaction_date"].min().date()), str(cal["transaction_date"].max().date())],
            "holdout": [str(hold["transaction_date"].min().date()), str(hold["transaction_date"].max().date())],
        },
        "selection": {"metric": "mean fold MAE, price per sq ft", "mean_fold_mae": mean_mae, "folds": fold_scores},
        "holdout": holdout,
        "interval": {
            "method": "split conformal in time order, per property type",
            "level": conformal.level,
            "quantiles_log": conformal.quantiles,
            "pooled_log": conformal.pooled,
            "holdout_coverage": conformal.coverage,
            "coverage_by_segment": conformal.coverage_by_segment,
            "justified": conformal.justified,
        },
    }
    (out / "metadata.json").write_text(json.dumps(metadata, indent=1), encoding="utf-8")
    (out / "model-card.md").write_text(model_card(metadata), encoding="utf-8")
    return metadata


def model_card(m: dict) -> str:
    h = m["holdout"][m["algorithm"]]
    lines = [f"# Model card: {m['version']}", ""]
    if m["is_demo"]:
        lines += ["**TRAINED ON SYNTHETIC TEST DATA. NOT A REAL MODEL; ITS FIGURES MEAN NOTHING ABOUT DUBAI.**", ""]
    lines += [
        f"- Chosen algorithm: {m['algorithm']} (lowest mean MAE over {len(m['selection']['folds'][m['algorithm']])} "
        "quarterly time folds)",
        f"- Data: {m['periods']['data'][0]} to {m['periods']['data'][1]}, {m['rows']:,} market sales; "
        f"versions: {', '.join(m['dataset_versions'])}",
        f"- Hold-out (never used for selection): {m['periods']['holdout'][0]} to {m['periods']['holdout'][1]}",
        "",
        "## Hold-out results",
        "",
        "| Model | MAE (AED/sq ft) | RMSE | R2 | MAPE % | MAE (AED value) |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for name, r in m["holdout"].items():
        p, v = r["price_per_sqft"], r["value_aed"]
        r2 = "n/a" if p["r2"] is None else f"{p['r2']:.3f}"
        lines.append(f"| {name} | {p['mae']:,.0f} | {p['rmse']:,.0f} | {r2} | {p['mape_pct']:.1f} | {v['mae']:,.0f} |")
    i = m["interval"]
    lines += [
        "",
        "## Interval",
        "",
        f"{i['method']}; target {i['level']:.0%}; measured hold-out coverage "
        + ("n/a" if i["holdout_coverage"] is None else f"{i['holdout_coverage']:.1%}")
        + (". Shown to users." if i["justified"] else ". Not within 5 points of the target, so NOT shown to users."),
        "",
        "## Limits",
        "",
        "- An estimate from past registered sales, not an official or certified valuation.",
        "- Communities or segments with fewer than the minimum comparable sales get no estimate.",
        f"- Chosen model, hold-out MAE: AED {h['price_per_sqft']['mae']:,.0f} per sq ft.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    s = get_settings()
    path = latest_cleaned(Path(s.data_dir), "sales")
    if path is None:
        print("No imported DLD sales: import the Dubai Data transactions first.", file=sys.stderr)
        return 2
    manifest = json.loads(path.with_name("manifest.json").read_text(encoding="utf-8"))
    try:
        m = train(pd.read_parquet(path), dataset_versions=[manifest["version_label"]], model_dir=Path(s.model_dir))
    except NotEnoughData as exc:
        print(str(exc), file=sys.stderr)
        return 2
    mae = m["holdout"][m["algorithm"]]["price_per_sqft"]["mae"]
    print(f"trained {m['version']}: {m['algorithm']}, hold-out MAE {mae:,.0f} AED/sq ft")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
