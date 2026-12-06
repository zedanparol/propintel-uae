"""Time-ordered validation and conformal prediction intervals.

Folds expand by quarter: train on everything before quarter T, test on quarter T. The
last HOLDOUT_MONTHS months are never used for model selection; they give the reported
figures. Random splits are never used, because they would let a model learn from sales
that happened after the ones it is tested on.

Intervals are split-conformal in time order: residuals on a calibration window that
follows the training data give a per-segment quantile; coverage is then measured on the
hold-out, and an interval is shown only if that coverage is close to the target.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

HOLDOUT_MONTHS = 6
CALIBRATION_MONTHS = 3
TARGET_COVERAGE = 0.80
COVERAGE_TOLERANCE = 0.05
MIN_SEGMENT_CALIBRATION = 30


def quarterly_folds(
    dates: pd.Series, n_folds: int = 4, min_train_quarters: int = 4
) -> list[tuple[np.ndarray, np.ndarray]]:
    """Expanding-window folds over the data before the hold-out. Returns (train_idx, test_idx) positions."""
    cutoff = dates.max() - pd.DateOffset(months=HOLDOUT_MONTHS)
    quarters = dates.dt.to_period("Q")
    usable = dates <= cutoff
    available = sorted(quarters[usable].unique())
    if len(available) < min_train_quarters + 1:
        return []
    test_quarters = (
        available[-n_folds:] if len(available) - n_folds >= min_train_quarters else available[min_train_quarters:]
    )
    folds = []
    q = quarters.to_numpy()
    for tq in test_quarters:
        train = np.flatnonzero((q < tq) & usable.to_numpy())
        test = np.flatnonzero((q == tq) & usable.to_numpy())
        if len(train) and len(test):
            folds.append((train, test))
    return folds


def holdout_split(dates: pd.Series) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(train, calibration, holdout) positions in time order."""
    end = dates.max()
    hold_start = end - pd.DateOffset(months=HOLDOUT_MONTHS)
    cal_start = hold_start - pd.DateOffset(months=CALIBRATION_MONTHS)
    d = dates.to_numpy()
    train = np.flatnonzero(d <= np.datetime64(cal_start))
    cal = np.flatnonzero((d > np.datetime64(cal_start)) & (d <= np.datetime64(hold_start)))
    hold = np.flatnonzero(d > np.datetime64(hold_start))
    return train, cal, hold


def metrics(y_true_ppsf: np.ndarray, y_pred_ppsf: np.ndarray, size_sqft: np.ndarray) -> dict:
    """MAE, RMSE, R2 and MAPE on price per sq ft and on the implied AED value."""
    out = {}
    for name, t, p in (
        ("price_per_sqft", y_true_ppsf, y_pred_ppsf),
        ("value_aed", y_true_ppsf * size_sqft, y_pred_ppsf * size_sqft),
    ):
        err = p - t
        ss_res = float(np.sum(err**2))
        ss_tot = float(np.sum((t - t.mean()) ** 2))
        out[name] = {
            "mae": float(np.mean(np.abs(err))),
            "rmse": float(np.sqrt(np.mean(err**2))),
            "r2": 1 - ss_res / ss_tot if ss_tot > 0 else None,
            "mape_pct": float(np.mean(np.abs(err) / t) * 100),  # prices are always positive
            "n": len(t),
        }
    return out


@dataclass
class Conformal:
    """Absolute log-residual quantiles per segment (property type), with a pooled fallback."""

    quantiles: dict[str, float]
    pooled: float
    level: float
    coverage: float | None = None
    coverage_by_segment: dict[str, float] | None = None
    justified: bool = False

    @classmethod
    def fit(cls, residuals: np.ndarray, segments: np.ndarray, level: float = TARGET_COVERAGE) -> Conformal:
        def q(r: np.ndarray) -> float:
            n = len(r)
            rank = min(1.0, np.ceil((n + 1) * level) / n)
            return float(np.quantile(np.abs(r), rank, method="higher"))

        quantiles = {
            str(seg): q(residuals[segments == seg])
            for seg in np.unique(segments)
            if (segments == seg).sum() >= MIN_SEGMENT_CALIBRATION
        }
        return cls(quantiles, q(residuals), level)

    def width(self, segment: str) -> float:
        return self.quantiles.get(str(segment), self.pooled)

    def check(self, residuals: np.ndarray, segments: np.ndarray) -> Conformal:
        """Measure coverage on held-out data; intervals are justified only if close to the target."""
        widths = np.array([self.width(s) for s in segments])
        inside = np.abs(residuals) <= widths
        self.coverage = float(inside.mean()) if len(inside) else None
        self.coverage_by_segment = {
            str(s): float(inside[segments == s].mean()) for s in np.unique(segments) if (segments == s).sum() >= 30
        }
        self.justified = self.coverage is not None and abs(self.coverage - self.level) <= COVERAGE_TOLERANCE
        return self
