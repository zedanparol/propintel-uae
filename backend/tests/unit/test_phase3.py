"""Phase 3 on SYNTHETIC data: leakage-safe features, time folds, conformal intervals, training,
prediction and market analytics. Nothing here is a result about Dubai; models trained here
are marked is_demo and are never picked as the active model."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.errors import InsufficientDataError
from app.main import app
from app.ml import train as training
from app.ml.features import month_number, prior_stats
from app.ml.validation import Conformal, holdout_split, quarterly_folds
from app.pipelines.run import ingest_file
from app.services import market, valuation
from tests.unit.test_dubai_data_layouts import _dd_rent, _dd_sale


def synthetic_sales(n: int = 6000, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.to_datetime("2023-01-01") + pd.to_timedelta(rng.integers(0, 3 * 365, n), unit="D")
    area = rng.choice(["Synthetic North", "Synthetic South", "Synthetic Bay"], n)
    ptype = rng.choice(["Unit", "Villa"], n, p=[0.8, 0.2])
    beds = rng.integers(0, 4, n)
    size = np.where(ptype == "Unit", 500 + beds * 350, 2500 + beds * 600) * rng.uniform(0.85, 1.15, n)
    base = pd.Series(area).map({"Synthetic North": 1400, "Synthetic South": 1000, "Synthetic Bay": 2000}).to_numpy()
    months = (dates.year - 2023) * 12 + dates.month
    ppsf = base * (1 + 0.01 * months) * np.where(ptype == "Villa", 0.9, 1.0) * rng.lognormal(0, 0.08, n)
    return pd.DataFrame(
        {
            "transaction_date": dates,
            "trans_group": "Sales",
            "is_market_sale": True,
            "is_outlier": False,
            "area_name": area,
            "property_type": ptype,
            "property_sub_type": np.where(ptype == "Unit", "Flat", "Villa"),
            "registration_type": rng.choice(["ready", "off_plan"], n),
            "bedrooms": beds,
            "size_sqft": size.round(1),
            "price_per_sqft": ppsf.round(2),
            "amount_aed": (ppsf * size).round(0),
            "has_parking": True,
            "project_number": rng.integers(1, 30, n),
        }
    )


def test_history_features_never_see_the_same_or_a_later_month() -> None:
    df = synthetic_sales(800)
    month = month_number(df["transaction_date"])
    before = prior_stats(df["area_name"], month, df["price_per_sqft"])
    last_month = month.max()
    changed = df.copy()
    changed.loc[month == last_month, "price_per_sqft"] *= 100  # change the latest month only
    after = prior_stats(changed["area_name"], month, changed["price_per_sqft"])
    pd.testing.assert_frame_equal(before, after)  # nothing, including the latest month itself, used it


def test_folds_and_holdout_are_in_time_order() -> None:
    dates = synthetic_sales(3000)["transaction_date"].sort_values().reset_index(drop=True)
    folds = quarterly_folds(dates)
    assert folds
    for train_idx, test_idx in folds:
        assert dates.iloc[train_idx].max() < dates.iloc[test_idx].min()
    train_idx, cal_idx, hold_idx = holdout_split(dates)
    assert (
        dates.iloc[train_idx].max()
        < dates.iloc[cal_idx].min()
        <= dates.iloc[cal_idx].max()
        < dates.iloc[hold_idx].min()
    )
    assert all(dates.iloc[t].max() < dates.iloc[hold_idx].min() for _, t in folds)  # selection never sees the hold-out


def test_conformal_interval_reaches_its_target_coverage() -> None:
    rng = np.random.default_rng(1)
    cal, hold = rng.normal(0, 0.1, 4000), rng.normal(0, 0.1, 4000)
    seg = np.array(["Unit"] * 4000)
    c = Conformal.fit(cal, seg).check(hold, seg)
    assert abs(c.coverage - 0.80) < 0.03 and c.justified
    wider = Conformal.fit(cal, seg).check(rng.normal(0, 0.3, 4000), seg)  # the market moved: coverage collapses
    assert not wider.justified


@pytest.fixture
def trained(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict:
    meta = training.train(
        synthetic_sales(), dataset_versions=["synthetic-test-data"], model_dir=tmp_path / "models", is_demo=True
    )
    monkeypatch.setattr(valuation, "get_settings", lambda: Settings(model_dir=tmp_path / "models"))
    valuation._load.cache_clear()
    return meta


def test_training_compares_three_models_and_marks_synthetic_runs_as_demo(trained: dict, tmp_path: Path) -> None:
    assert set(trained["holdout"]) == {"linear_regression", "random_forest", "xgboost"}
    assert trained["algorithm"] in trained["holdout"] and trained["is_demo"]
    assert trained["version"].endswith("-demo")
    card = (tmp_path / "models" / trained["version"] / "model-card.md").read_text(encoding="utf-8")
    assert "SYNTHETIC TEST DATA" in card
    assert trained["periods"]["train"][1] < trained["periods"]["holdout"][0]


def test_a_demo_model_is_never_the_active_model(trained: dict) -> None:
    assert valuation.active_model() is None
    r = TestClient(app).post(
        "/api/v1/valuation/predict",
        json={"community": "Synthetic North", "property_type": "Unit", "bedrooms": 1, "size_sqft": 850},
    )
    assert r.status_code == 503 and "No valuation model" in r.json()["error"]["message"]


def test_prediction_has_value_factors_and_refuses_thin_segments(trained: dict) -> None:
    out = valuation.predict(
        {"community": "Synthetic North", "property_type": "Unit", "bedrooms": 1, "size_sqft": 850}, allow_demo=True
    )
    assert out["is_demo_model"] and out["estimated_value"].kind == "estimate"
    assert out["estimated_value"].provenance.is_demo
    assert 400_000 < out["estimated_value"].value < 3_000_000
    assert out["comparable_sales"] >= 10 and len(out["main_factors"]) == 5
    if out["interval"]:
        assert out["interval"]["value_low_aed"] < out["estimated_value"].value < out["interval"]["value_high_aed"]
    with pytest.raises(InsufficientDataError, match="Not enough comparable sales"):
        valuation.predict({"community": "Nowhere", "property_type": "Unit", "bedrooms": 1, "size_sqft": 850}, True)


def test_market_overview_suppresses_small_samples_and_says_when_data_is_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = tmp_path / "data"
    monkeypatch.setattr(market, "get_settings", lambda: Settings(data_dir=data))
    assert market.overview()["status"] == "unavailable"

    sales = [_dd_sale(i) for i in range(40)]  # 40 one-bed flats in Synthetic Area One
    rents = [_dd_rent(i, ejari_property_sub_type_en="1 bed room+hall") for i in range(35)]
    pd.DataFrame(sales).to_csv(tmp_path / "s.csv", index=False)
    pd.DataFrame(rents).to_csv(tmp_path / "r.csv", index=False)
    ingest_file("sales", tmp_path / "s.csv", source_key="dubai_data_dld", data_dir=data)
    ingest_file("rents", tmp_path / "r.csv", source_key="dubai_data_dld", data_dir=data)
    market._read.cache_clear()

    out = market.overview(months=0)
    figures = {f.label: f for f in out["figures"]}
    assert out["status"] == "ok" and figures["Recorded market sales"].value == 40
    assert figures["Median price per sq ft"].value is not None and figures["Median price per sq ft"].kind == "record"
    yield_figure = figures["Gross rental yield (typical segment)"]
    assert yield_figure.kind == "calculated" and yield_figure.value == pytest.approx(
        85000 / pd.DataFrame(sales)["actual_worth"].astype(float).median() * 100, abs=0.01
    )

    communities = market.communities(months=0)
    assert communities["communities"][0]["sales"] == 40 and communities["communities"][0]["median_price_aed"]
    first = communities["communities"][0]
    assert first["gross_yield_pct"] == pytest.approx(yield_figure.value, abs=0.01)
    assert first["yield_segments"] == 1 and first["rent_contracts"] == 35
    assert communities["rents_status"] == "ok" and communities["yield"]["kind"] == "calculated"
    trends = market.trends("M")  # all 40 synthetic sales fall in March 2026
    assert [(p["period"], p["sales"]) for p in trends["points"]] == [("2026-03", 40)]
    assert trends["points"][0]["median_price_per_sqft"] is not None
    thin = market.trends("M", property_type="Villa")  # no villas: nothing to show, not zero
    assert thin["points"] == []


def test_cpi_series_and_adjustment_from_imported_data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import json

    from app.services import economics
    from tests.unit.test_pipeline_worldbank import _payload

    data = tmp_path / "data"
    monkeypatch.setattr(economics, "get_settings", lambda: Settings(data_dir=data))
    assert economics.series()["status"] == "unavailable"
    raw = tmp_path / "wb.json"
    raw.write_text(json.dumps(_payload()), encoding="utf-8")
    ingest_file("worldbank", raw, source_key="world_bank", retrieval_method="download", data_dir=data)

    out = economics.series()
    cpi = next(s for s in out["series"] if s["key"] == "world_bank_fp_cpi_totl")
    assert cpi["base"] == "2010=100" and cpi["points"] == [
        {"period": "2024", "value": 118.5},
        {"period": "2025", "value": 120.0},
    ]
    assert "Dubai CPI" in out["missing"][0] and "not an official" in out["note"]
    adj = economics.adjust(1_000_000, "2024", "2025", "world_bank_fp_cpi_totl")
    assert adj["real_aed"] == pytest.approx(1_000_000 * 120.0 / 118.5, abs=0.01) and adj["kind"] == "calculated"
