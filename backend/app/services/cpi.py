"""CPI helpers: purchasing-power adjustment and chain-linked rebasing.

A CPI-adjusted property price is a purchasing-power comparison (what a past price
is worth in reference-period dirhams), not an official residential price index.
"""

from __future__ import annotations

from collections.abc import Mapping


class CpiError(ValueError):
    pass


def real_price(nominal_aed: float, cpi_at_price: float, cpi_reference: float) -> float:
    """Historical nominal price expressed in reference-period AED:
    nominal x (CPI reference period / CPI historical period)."""
    if cpi_at_price <= 0 or cpi_reference <= 0:
        raise CpiError("CPI values must be positive.")
    return nominal_aed * (cpi_reference / cpi_at_price)


def rebase(series: Mapping[str, float], new_base_period: str, base_value: float = 100.0) -> dict[str, float]:
    """Re-express a single index series so that `new_base_period` equals `base_value`."""
    if new_base_period not in series:
        raise CpiError(f"Base period {new_base_period} is not in the series.")
    anchor = series[new_base_period]
    if anchor <= 0:
        raise CpiError("The base-period value must be positive.")
    return {p: v / anchor * base_value for p, v in series.items()}


def chain_link(old: Mapping[str, float], new: Mapping[str, float], link_period: str) -> tuple[dict[str, float], float]:
    """Join an older index (old base) onto a newer one (new base) using an overlap
    period: old values are multiplied by new[link] / old[link]. Periods present in
    both keep the new series' published value. Returns (linked series, factor)."""
    if link_period not in old or link_period not in new:
        raise CpiError(f"Link period {link_period} must exist in both series.")
    if old[link_period] <= 0:
        raise CpiError("The link-period value of the old series must be positive.")
    factor = new[link_period] / old[link_period]
    linked = {p: v * factor for p, v in old.items() if p not in new}
    linked.update(new)
    return dict(sorted(linked.items())), factor


def inflation_rate(series: Mapping[str, float], period: str, previous_period: str) -> float:
    """Percentage change between two periods of the same index."""
    if period not in series or previous_period not in series:
        raise CpiError("Both periods must exist in the series.")
    return (series[period] / series[previous_period] - 1) * 100
