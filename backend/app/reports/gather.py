"""Everything an investment report needs, gathered from the tools that own each figure.

No figure here is written by a language model: yields, cash flows and the scenario come from the
deterministic finance engine; comparables and rents are DLD records; the estimate comes from the
valuation model; CPI is the World Bank series. When a source is missing the section says why,
instead of being filled with invented numbers.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from app.core.config import get_settings
from app.core.errors import AppError
from app.schemas.common import DISCLAIMER
from app.services import economics, market, valuation
from app.services.finance import InvestmentInputs, InvestmentResult, analyse

COMPARABLE_MONTHS = 24
RENT_MONTHS = 12
MAX_COMPARABLES = 12


@dataclass
class PropertyDetails:
    community: str | None = None
    property_type: str | None = None  # "Unit" or "Villa"
    bedrooms: int | None = None
    size_sqft: float | None = None
    title: str | None = None


@dataclass
class Section:
    """A part of the report that may be unavailable; `reason` says why when it is."""

    available: bool
    reason: str | None = None
    data: dict = field(default_factory=dict)


@dataclass
class Risk:
    level: str  # "serious" | "warning" | "note"
    title: str
    detail: str


@dataclass
class ReportData:
    generated_at: datetime
    property: PropertyDetails
    inputs: InvestmentInputs
    input_kinds: dict[str, str]
    result: InvestmentResult
    sensitivity: list[dict]
    comparables: Section
    rents: Section
    valuation: Section
    signal: dict | None
    trend: Section
    cpi: Section
    analysis: Section
    risks: list[Risk]
    sources: list[dict]
    limitations: list[str]
    disclaimer: str


def _segment(df: pd.DataFrame, p: PropertyDetails) -> pd.DataFrame:
    if p.community:
        df = df[df["area_name"].str.casefold() == p.community.casefold()]
    if p.property_type:
        df = df[df["property_type"].str.casefold() == p.property_type.casefold()]
    if p.bedrooms is not None:
        df = df[df["bedrooms"] == p.bedrooms]
    return df


def _comparables(p: PropertyDetails) -> Section:
    if not p.community:
        return Section(False, "No community given, so there are no comparable sales to show.")
    s = market.sales()
    if s is None:
        return Section(False, "No DLD transactions are imported yet, so there are no comparable sales.")
    df = s.frame
    end = df["transaction_date"].max()
    df = _segment(df[df["transaction_date"] > end - pd.DateOffset(months=COMPARABLE_MONTHS)], p)
    minimum = get_settings().min_sample_size
    if df.empty:
        return Section(
            False, f"No market sales of this segment in {p.community} in the last {COMPARABLE_MONTHS} months of data."
        )
    recent = df.sort_values("transaction_date", ascending=False).head(MAX_COMPARABLES)
    rows = [
        {
            "date": r.transaction_date.date().isoformat(),
            "type": f"{r.property_type}{'' if pd.isna(r.bedrooms) else f', {int(r.bedrooms)} bed'}",
            "size_sqft": None if pd.isna(r.size_sqft) else float(r.size_sqft),
            "price_aed": float(r.amount_aed),
            "price_per_sqft": None if pd.isna(r.price_per_sqft) else float(r.price_per_sqft),
        }
        for r in recent.itertuples()
    ]
    enough = len(df) >= minimum
    return Section(
        True,
        None if enough else f"Only {len(df)} sales (minimum {minimum}): medians are not shown, rows are listed.",
        {
            "count": int(len(df)),
            "median_price_aed": float(df["amount_aed"].median()) if enough else None,
            "median_price_per_sqft": float(df["price_per_sqft"].median()) if enough else None,
            "period": [str(df["transaction_date"].min().date()), str(df["transaction_date"].max().date())],
            "rows": rows,
            "source": market.SALES_SOURCE,
            "version": s.version,
        },
    )


def _rents(p: PropertyDetails) -> Section:
    if not p.community:
        return Section(False, "No community given, so there are no registered rents to compare.")
    r = market.rents()
    if r is None:
        return Section(False, "No DLD rental contracts are imported yet, so the rent is your assumption only.")
    df = r.frame
    end = df["start_date"].max()
    df = _segment(df[df["start_date"] > end - pd.DateOffset(months=RENT_MONTHS)], p)
    minimum = get_settings().min_sample_size
    if len(df) < minimum:
        return Section(
            False, f"Only {len(df)} registered contracts for this segment in {p.community} (minimum {minimum})."
        )
    return Section(
        True,
        data={
            "count": int(len(df)),
            "median_annual_rent_aed": float(df["annual_amount_aed"].median()),
            "p25": float(df["annual_amount_aed"].quantile(0.25)),
            "p75": float(df["annual_amount_aed"].quantile(0.75)),
            "period": [str(df["start_date"].min().date()), str(df["start_date"].max().date())],
            "source": market.RENTS_SOURCE,
            "version": r.version,
        },
    )


def _valuation(p: PropertyDetails) -> Section:
    if not (p.community and p.property_type and p.size_sqft):
        return Section(False, "Community, property type and size are needed for a model estimate.")
    try:
        out = valuation.predict(
            {
                "community": p.community,
                "property_type": p.property_type,
                "bedrooms": p.bedrooms,
                "size_sqft": p.size_sqft,
            }
        )
    except AppError as exc:  # no model yet, or too few comparables: say so
        return Section(False, str(exc))
    est = out["estimated_value"]
    return Section(
        True,
        data={
            "value_aed": est.value,
            "price_per_sqft": out["estimated_price_per_sqft"].value,
            "interval": out["interval"],
            "interval_note": out["interval_note"],
            "reliability": out["reliability"],
            "comparable_sales": out["comparable_sales"],
            "factors": out["main_factors"],
            "model_version": out["model_version"],
            "as_of": out["as_of"],
            "source": est.provenance.source if est.provenance else None,
        },
    )


def _signal(price: float, val: Section) -> dict | None:
    """Design plan 3: below / within / above the estimated range, never 'undervalued' alone."""
    interval = val.data.get("interval") if val.available else None
    if not interval:
        return None
    low, high = interval["value_low_aed"], interval["value_high_aed"]
    level = interval["level"]
    rng = (
        f"the estimated range AED {low:,.0f} to {high:,.0f} ({level:.0%} "
        f"interval, {val.data['comparable_sales']} comparable sales)"
    )
    if price < low:
        return {"signal": "below", "label": "Potentially undervalued", "text": f"AED {price:,.0f} is below {rng}."}
    if price > high:
        return {"signal": "above", "label": "Potentially overpriced", "text": f"AED {price:,.0f} is above {rng}."}
    return {"signal": "within", "label": "Fairly priced", "text": f"AED {price:,.0f} is within {rng}."}


def _trend(p: PropertyDetails) -> Section:
    if not p.community:
        return Section(False, "No community given.")
    t = market.trends("Q", p.community, p.property_type)
    if t.get("status") != "ok":
        return Section(False, "No DLD transactions are imported yet, so there is no price history.")
    points = [x for x in t["points"] if x["median_price_per_sqft"] is not None]
    if len(points) < 2:
        return Section(False, f"Fewer than two quarters with enough sales in {p.community}.")
    return Section(True, data={"points": points, "source": t["source"], "version": t["dataset_version"]})


def _cpi() -> Section:
    out = economics.series()
    uae = next((s for s in out.get("series", []) if s["key"] == "world_bank_fp_cpi_totl"), None)
    rate = next((s for s in out.get("series", []) if s["key"] == "world_bank_fp_cpi_totl_zg"), None)
    if uae is None:
        return Section(False, "No CPI series imported.")
    return Section(
        True,
        data={
            "points": uae["points"][-11:],
            "latest_inflation_pct": rate["points"][-1]["value"] if rate else None,
            "latest_year": rate["points"][-1]["period"] if rate else None,
            "source": uae["source"],
            "licence": uae.get("licence"),
            "version": uae["dataset_version"],
        },
    )


def _analysis(run_id: str | None) -> Section:
    if not run_id:
        return Section(False, "No AI analyst run attached.")
    path = Path(get_settings().data_dir) / "analyses" / f"{run_id}.json"
    if not path.exists():
        return Section(False, "The attached analyst run was not found.")
    run = json.loads(path.read_text(encoding="utf-8"))
    return Section(
        True,
        data={
            "question": run.get("question"),
            "answer": run.get("answer", []),
            "limitations": run.get("limitations", []),
            "evidence": [
                {k: e.get(k) for k in ("id", "kind", "label", "value", "unit", "source")}
                for e in run.get("evidence", [])
            ],
            "run_id": run_id,
        },
    )


def _sensitivity(i: InvestmentInputs, base: InvestmentResult) -> list[dict]:
    """What-if rows, each a full re-run of the finance engine with one input changed."""
    rows = [{"scenario": "Your assumptions", "result": base}]
    rows.append({"scenario": "Rent 10% lower", "result": analyse(replace(i, annual_rent_aed=i.annual_rent_aed * 0.9))})
    rows.append(
        {
            "scenario": "Vacancy 5 points higher",
            "result": analyse(replace(i, vacancy_rate=min(0.95, i.vacancy_rate + 0.05))),
        }
    )
    if i.financing:
        f = replace(i.financing, interest_rate_annual=i.financing.interest_rate_annual + 0.01)
        rows.append({"scenario": "Interest rate 1 point higher", "result": analyse(replace(i, financing=f))})
    out = []
    for r in rows:
        res: InvestmentResult = r["result"]
        out.append(
            {
                "scenario": r["scenario"],
                "net_yield_pct": res.net_yield_pct,
                "monthly_cash_flow_aed": res.monthly_cash_flow_aed,
                "total_return_aed": res.total_return_aed,
            }
        )
    # Exit value 10% lower: the same run, with 10% less sale price after selling costs.
    drop = 0.10 * base.exit_value_aed * (1 - i.selling_cost_rate)
    out.append(
        {
            "scenario": "Value at exit 10% lower",
            "net_yield_pct": base.net_yield_pct,
            "monthly_cash_flow_aed": base.monthly_cash_flow_aed,
            "total_return_aed": base.total_return_aed - drop,
        }
    )
    return out


def _risks(
    i: InvestmentInputs, r: InvestmentResult, rents: Section, cpi: Section, val: Section, signal: dict | None
) -> list[Risk]:
    risks: list[Risk] = []
    if r.annual_cash_flow_aed < 0:
        risks.append(
            Risk(
                "serious",
                "Negative cash flow",
                f"Year-1 cash flow is AED {r.annual_cash_flow_aed:,.0f}: the property costs more than it brings in.",
            )
        )
    if r.break_even_occupancy_pct is not None and r.break_even_occupancy_pct > 90:
        risks.append(
            Risk(
                "warning",
                "Little room for vacancy",
                f"Break-even occupancy is {r.break_even_occupancy_pct:.1f}%: a short vacancy turns cash flow negative.",
            )
        )
    if i.financing and r.net_yield_pct < i.financing.interest_rate_annual * 100:
        risks.append(
            Risk(
                "warning",
                "Borrowing costs more than the property yields",
                f"Net yield {r.net_yield_pct:.2f}% is below the "
                f"{i.financing.interest_rate_annual * 100:.2f}% interest rate (negative leverage).",
            )
        )
    infl = cpi.data.get("latest_inflation_pct") if cpi.available else None
    if infl is not None and r.net_yield_pct < infl:
        risks.append(
            Risk(
                "note",
                "Yield below inflation",
                f"Net yield {r.net_yield_pct:.2f}% is below UAE consumer "
                f"price inflation of {infl:.2f}% in {cpi.data['latest_year']}.",
            )
        )
    if not rents.available:
        risks.append(
            Risk("warning", "Rent not checked against records", rents.reason or "No registered rents to compare.")
        )
    elif rents.available and i.annual_rent_aed > rents.data["p75"]:
        risks.append(
            Risk(
                "warning",
                "Rent above most registered contracts",
                f"Your rent AED {i.annual_rent_aed:,.0f} is above the upper quartile (AED "
                f"{rents.data['p75']:,.0f}) of {rents.data['count']} registered contracts.",
            )
        )
    if i.service_charges_aed == 0 and i.maintenance_aed == 0:
        risks.append(
            Risk(
                "warning",
                "Costs not entered",
                "Service charges and maintenance are zero, so net yield and cash flow are overstated.",
            )
        )
    if i.appreciation_rate > 0:
        risks.append(
            Risk(
                "note",
                "Return depends on assumed growth",
                f"The total return assumes {i.appreciation_rate * 100:.1f}% "
                f"capital growth a year. Growth is not guaranteed.",
            )
        )
    if signal and signal["signal"] == "above":
        risks.append(Risk("warning", "Price above the estimated range", signal["text"]))
    if not val.available:
        risks.append(Risk("note", "No independent value estimate", val.reason or "No model estimate."))
    return risks


def gather(
    prop: PropertyDetails, inputs: InvestmentInputs, input_kinds: dict[str, str], analysis_run_id: str | None = None
) -> ReportData:
    result = analyse(inputs)
    comparables = _comparables(prop)
    rents = _rents(prop)
    val = _valuation(prop)
    signal = _signal(inputs.purchase_price_aed, val)
    cpi = _cpi()
    risks = _risks(inputs, result, rents, cpi, val, signal)
    sources = [
        {"name": "PropIntel finance engine", "detail": "Deterministic calculations (finance-engine/1)", "licence": None}
    ]
    if comparables.available:
        sources.append(
            {
                "name": market.SALES_SOURCE,
                "detail": f"Dubai Data, version {comparables.data['version']}",
                "licence": "Dubai Data Open Data Licence",
            }
        )
    if rents.available:
        sources.append(
            {
                "name": market.RENTS_SOURCE,
                "detail": f"Dubai Data, version {rents.data['version']}",
                "licence": "Dubai Data Open Data Licence",
            }
        )
    if val.available:
        sources.append(
            {
                "name": val.data["source"] or "Valuation model",
                "detail": f"Model {val.data['model_version']}",
                "licence": None,
            }
        )
    if cpi.available:
        sources.append(
            {"name": cpi.data["source"], "detail": f"Version {cpi.data['version']}", "licence": cpi.data.get("licence")}
        )
    limitations = [
        "Historical records describe past registered deals, not properties currently for sale or their asking prices.",
        "Yields and cash flows are calculations on the inputs shown; every input marked as an assumption is yours.",
        "The five-year scenario is arithmetic on fixed growth rates, not a forecast.",
        "CPI is general consumer price inflation in the UAE, not a property price index.",
    ]
    if val.available:
        limitations.append(
            "The value estimate is a model prediction with the range shown, not an official or certified valuation."
        )
    for s in (comparables, rents, val):
        if not s.available and s.reason:
            limitations.append(s.reason)
    return ReportData(
        generated_at=datetime.now(UTC),
        property=prop,
        inputs=inputs,
        input_kinds=input_kinds,
        result=result,
        sensitivity=_sensitivity(inputs, result),
        comparables=comparables,
        rents=rents,
        valuation=val,
        signal=signal,
        trend=_trend(prop),
        cpi=cpi,
        analysis=_analysis(analysis_run_id),
        risks=risks,
        sources=sources,
        limitations=list(dict.fromkeys(limitations)),
        disclaimer=DISCLAIMER + " This report is not a certified property valuation or a recommendation to invest.",
    )
