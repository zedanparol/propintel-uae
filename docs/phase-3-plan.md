# Phase 3 plan: analytics engine, valuation model, CPI analysis

The brief's Phase 3 asks for four things: an analytics engine, a valuation model, an evaluation
of that model's performance, and the rental and financial calculations. The last of these
already exists as the deterministic finance engine. This plan says what will be built, how it
avoids misleading numbers, and **what real data each part needs**. No model metric is reported
until it has been measured on the imported DLD data. Synthetic data is used only in tests and is
never presented as a result.

## 1. Analytics engine

**Endpoints** (from the brief): `GET /api/v1/market/overview`, `/market/communities`,
`/market/trends`, `/transactions`, `/rentals`, and `/economics/cpi`.

| Figure | Definition | Evidence kind |
| --- | --- | --- |
| Recorded transactions, total value | Count and sum of **market sales** (`trans_group = Sales`). Rows flagged as outliers or conflicting duplicates are excluded and counted separately | DLD record (aggregate) |
| Median price, median price per sq ft | Median over the same rows, per period and segment | Calculated |
| Registered rental contracts, median annual rent | Single-unit contracts with no outlier flag | Calculated |
| Average gross rental yield | Median annual rent over median price **within the same community, type and bedrooms, in the same period**, shown only when both samples reach `min_sample_size` (30) | Calculated |
| Trends | Monthly or quarterly medians with the count of each point; a point below the minimum is shown as "too few sales" rather than drawn | Calculated |
| Coverage and freshness | Reporting period from the manifest; the dataset version | Record |

Every response carries `period`, `sample_size`, `dataset_version` and `evidence_kind`, which
the brief's provenance rule requires.

**Needs:** imported DLD sales and rents (Dubai Data), and the area lookup to name communities
consistently.

## 2. Valuation model

**Target:** log(price per sq ft) of market sales of units and villas. Outliers and conflicting
duplicates are excluded. The output is converted back to AED and AED per sq ft.

**Features.** Only those available when the prediction is made, so the model never sees the
future:

| Feature | Notes |
| --- | --- |
| Size (sq ft), bedrooms, property type and sub-type, registration type (off-plan or ready), parking | From the record |
| Community | Target-encoded from the training window only (smoothed towards the city median) |
| Historical community median price per sq ft | Rolling median over the 12 months **before** the transaction's month |
| Project-level history | Prior median and count for the same `project_number`, when it has at least 10 earlier sales |
| Time | Months since the start of the data, plus month of year |

**Models compared:** Linear Regression (the baseline), Random Forest and XGBoost, as the brief
requires.

**Time-aware validation.** Folds expand by quarter: train on everything up to quarter T, test
on quarter T+1. The final six months are held out for the reported figures. Random splits are
never used. Metrics are MAE, RMSE and R² on AED per sq ft and on AED, and MAPE (valid because
prices are positive), per fold and overall, per property type.

**Prediction interval.** Split-conformal, done in time order. Residuals come from a
calibration quarter that follows the training data, are kept per segment, and give an 80%
interval. The interval is shown only when its **measured coverage on the hold-out** is within
5 points of 80%; otherwise the interval is not shown.

**Reliability indicator:**

- **High:** at least 30 comparable sales in the last 24 months and an interval within ±15%.
- **Medium:** 10 to 29 comparable sales, or an interval within ±25%.
- Otherwise the response says "**Not enough comparable sales to judge**" and returns no value
  (`min_comparables` = 10).

**Explanations.** SHAP TreeExplainer on the chosen model, giving the top five factors in plain
words (for example "Community median in the past 12 months: +8%").

**Endpoint:** `POST /api/v1/valuation/predict` returns:

- the value in AED and per sq ft;
- the interval, when justified;
- the model version;
- reliability;
- the comparable count;
- the main factors;
- a disclaimer that this is not an official valuation.

**Versioning.** Each training run writes `models/artifacts/<version>/` containing the model,
the metrics JSON, the dataset versions used, and the feature list. It also writes a
`ModelVersion` row once the database is available. `docs/model-card.md` is generated from that
run's real metrics.

**Needs:** DLD sales with full history, at least two complete years for meaningful time folds;
the area lookup.

## 3. Inflation analysis

- **Series.** Dubai prices use the Dubai CPI: Dubai Data's 2021 = 100 series covers 2022 to 2025.
  The 2015 to 2021 monthly changes are chained only once their meaning (month-on-month change)
  is confirmed. The UAE-wide World Bank annual CPI is shown as a separate national series, never
  spliced into the Dubai one.
- **Real price:** nominal × (CPI of the reference period / CPI of the historical period), in
  the reference period's AED. Every chart says: "a purchasing-power comparison, not an
  official property price index". DLD's own sale index is shown next to it, as published.
- **Base changes:** each link factor is written to the transformation log of the CPI linking run.

**Needs:** the Dubai CPI file (724471), the monthly-change files (726584, and 726598 for the
link), and DLD sales.

## 4. Order of work

1. **Can start now, without real data.** The analytics service and endpoints, the feature
   builder with leakage tests, the time-fold splitter, conformal intervals and the CPI linking
   step. All are tested on synthetic data marked as such, and no metric from synthetic data is
   reported.
2. **After the Dubai Data import.** Train the three models, write the evaluation report and
   model card from the real run, and switch the map's records panel and the dashboard to real
   figures.
3. **Map link.** Once valuations exist, the 3D map can show a valuation signal per building:
   "Potentially undervalued / Fairly priced / Potentially overpriced", always with its range
   and its comparable count.

## Status (2026-12-06, evening)

Built and tested (148 tests pass; every model test uses synthetic data marked as demo):

- **Analytics.** `app/services/market.py`, with `GET /api/v1/market/overview`, `/communities` and
  `/trends`.
  - Figures cover market sales only. Flagged rows are excluded and counted.
  - Any figure from fewer than 30 rows is withheld, with the reason.
  - The gross yield is computed per matching segment.
  - Without data, each endpoint returns `status: "unavailable"`.
- **Model groundwork:**
  - `app/ml/features.py`: history features that use only earlier months. A test proves that
    changing the latest month changes no feature.
  - `app/ml/validation.py`: quarterly expanding folds, a time-ordered hold-out and split-conformal
    intervals with a coverage check.
  - `app/ml/train.py`: Linear Regression, Random Forest and XGBoost, writing artifacts and a
    model card. Run it with `propintel train-valuation`.
- **Prediction.** `POST /api/v1/valuation/predict` returns:
  - the value and the price per sq ft;
  - the interval, only when its coverage held;
  - reliability and the comparable count;
  - the top five SHAP factors.

  It returns 503 until a real (non-demo) model exists, and refuses segments with fewer than 10
  comparable sales.
- **CPI.** `GET /api/v1/economics/cpi` and `/economics/cpi/adjust` already serve the **real**
  World Bank UAE CPI (2010 = 100). The Dubai CPI joins when its file is imported, as a separate
  series that is never spliced into the UAE one.

**Waiting on data:** model training and evaluation, and the model card's real metrics, start once
the Dubai Data transactions are imported. No metric has been reported.
