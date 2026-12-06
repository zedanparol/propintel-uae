"""Agent tools: thin wrappers over the real services that turn results into Evidence.

No tool does arithmetic with an LLM. Statistics come from the imported DLD records,
estimates from the trained valuation model, calculations from the deterministic finance
engine, and CPI from imported official series. A tool that has no data says so and adds
a limitation instead of a number.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from app.agents.evidence import Ledger
from app.core.config import get_settings
from app.core.errors import InsufficientDataError, ServiceUnavailableError
from app.pipelines.normalize import area_key
from app.services import economics, market, valuation
from app.services.finance import InputError, InvestmentInputs, analyse

DEFAULT_VACANCY = 0.05
DEFAULT_MANAGEMENT = 0.05


@dataclass
class ToolResult:
    ok: bool
    data: dict = field(default_factory=dict)
    limitations: list[str] = field(default_factory=list)


def _period(dates: pd.Series) -> str | None:
    return f"{dates.min().date()} to {dates.max().date()}" if len(dates) else None


def resolve_community(frame: pd.DataFrame, name: str) -> tuple[pd.Series, str]:
    """Rows of a community named by the user: DLD area name or master project, normalised; an all-caps
    abbreviation (JVC) matches names whose initials it spells. Returns (mask, how it matched)."""
    key = area_key(name)
    areas = frame["area_name"].map(area_key)
    masters = frame["master_project"].map(area_key) if "master_project" in frame else pd.Series(None, index=frame.index)
    mask = (areas == key) | (masters == key)
    if mask.any():
        return mask, "name"
    if name.isupper() and 2 <= len(name) <= 5:

        def initials(v: object) -> str:
            return "".join(w[0] for w in str(v).split() if w) if isinstance(v, str) else ""

        mask = (masters.map(initials) == name.lower()) | (areas.map(initials) == name.lower())
        if mask.any():
            return mask, "initials"
    return pd.Series(False, index=frame.index), "none"


def community_evidence(ledger: Ledger, agent: str, name: str | None, years: int = 3) -> ToolResult:
    s = market.sales()
    if s is None:
        return ToolResult(False, limitations=["No DLD transactions are imported yet, so there are no sale records."])
    minimum = get_settings().min_sample_size
    frame = s.frame[s.frame["transaction_date"] > s.frame["transaction_date"].max() - pd.DateOffset(years=years)]
    if name:
        mask, how = resolve_community(frame, name)
        frame = frame[mask]
        if frame.empty:
            return ToolResult(False, limitations=[f"No recorded market sales match '{name}' in the imported data."])
        label = f"{name} ({', '.join(sorted(frame['area_name'].dropna().unique())[:3])})"
    else:
        label, how = "Dubai (all communities)", "citywide"
    period = _period(frame["transaction_date"])
    src = market.SALES_SOURCE
    n = len(frame)
    ids = [
        ledger.add(
            agent,
            "record",
            f"Market sales, {label}",
            float(n),
            "count",
            src,
            period=period,
            sample_size=n,
            dataset_version=s.version,
        ).id
    ]
    data = {"community": label, "matched_by": how, "sales": n, "period": period}
    limitations = []
    if n >= minimum:
        ids.append(
            ledger.add(
                agent,
                "record",
                f"Median sale price, {label}",
                float(frame["amount_aed"].median()),
                "AED",
                src,
                period=period,
                sample_size=n,
                dataset_version=s.version,
            ).id
        )
        ids.append(
            ledger.add(
                agent,
                "record",
                f"Median price per sq ft, {label}",
                float(frame["price_per_sqft"].median()),
                "AED/sqft",
                src,
                period=period,
                sample_size=n,
                dataset_version=s.version,
            ).id
        )
    else:
        limitations.append(f"{label}: only {n} market sales in the last {years} years, below the minimum of {minimum}.")
    r = market.rents()
    if r is not None:
        rents = r.frame[r.frame["start_date"] > r.frame["start_date"].max() - pd.DateOffset(years=years)]
        if name:
            rents = rents[resolve_community(rents, name)[0]]
        if len(rents) >= minimum:
            ids.append(
                ledger.add(
                    agent,
                    "record",
                    f"Median annual rent (single units), {label}",
                    float(rents["annual_amount_aed"].median()),
                    "AED",
                    market.RENTS_SOURCE,
                    period=_period(rents["start_date"]),
                    sample_size=len(rents),
                    dataset_version=r.version,
                ).id
            )
        else:
            limitations.append(f"{label}: only {len(rents)} registered rental contracts, below the minimum.")
    else:
        limitations.append("No DLD rental contracts are imported yet.")
    data["evidence"] = ids
    return ToolResult(True, data, limitations)


def valuation_evidence(
    ledger: Ledger, agent: str, community: str, ptype: str, beds: int | None, size: float
) -> ToolResult:
    try:
        out = valuation.predict({"community": community, "property_type": ptype, "bedrooms": beds, "size_sqft": size})
    except ServiceUnavailableError as exc:
        return ToolResult(False, limitations=[exc.message])
    except InsufficientDataError as exc:
        return ToolResult(False, limitations=[exc.message])
    v = out["estimated_value"]
    prov = v.provenance
    period = f"{prov.period_start} to {prov.period_end}"
    e_val = ledger.add(
        agent,
        "estimate",
        "Estimated market value",
        v.value,
        "AED",
        prov.source,
        period=period,
        sample_size=out["comparable_sales"],
        note=f"reliability {out['reliability']}",
    )
    e_ppsf = ledger.add(
        agent,
        "estimate",
        "Estimated price per sq ft",
        out["estimated_price_per_sqft"].value,
        "AED/sqft",
        prov.source,
        period=period,
    )
    data = {**out, "evidence": [e_val.id, e_ppsf.id]}
    data.pop("estimated_value"), data.pop("estimated_price_per_sqft")
    if out["interval"]:
        lo = ledger.add(agent, "estimate", "Value range, low end", out["interval"]["value_low_aed"], "AED", prov.source)
        hi = ledger.add(
            agent, "estimate", "Value range, high end", out["interval"]["value_high_aed"], "AED", prov.source
        )
        data["evidence"] += [lo.id, hi.id]
    return ToolResult(True, data)


def comparable_ppsf(ledger: Ledger, agent: str, community: str, ptype: str | None, beds: int | None) -> ToolResult:
    s = market.sales()
    if s is None:
        return ToolResult(False, limitations=["No DLD transactions imported."])
    f = s.frame[s.frame["transaction_date"] > s.frame["transaction_date"].max() - pd.DateOffset(months=24)]
    f = f[resolve_community(f, community)[0]]
    if ptype:
        f = f[f["property_type"] == ptype]
    if beds is not None:
        f = f[f["bedrooms"] == beds]
    if len(f) < get_settings().min_comparables:
        return ToolResult(False, limitations=[f"Only {len(f)} comparable sales in the last 24 months."])
    e = ledger.add(
        agent,
        "record",
        "Median price per sq ft of comparable sales (24 months)",
        float(f["price_per_sqft"].median()),
        "AED/sqft",
        market.SALES_SOURCE,
        period=_period(f["transaction_date"]),
        sample_size=len(f),
        dataset_version=s.version,
    )
    return ToolResult(True, {"evidence": [e.id], "value": e.value, "n": len(f)})


def comparable_rent(
    ledger: Ledger, agent: str, community: str | None, ptype: str | None, beds: int | None
) -> ToolResult:
    r = market.rents()
    if r is None:
        return ToolResult(False, limitations=["No DLD rental contracts imported, so comparable rent is unknown."])
    f = r.frame[r.frame["start_date"] > r.frame["start_date"].max() - pd.DateOffset(months=24)]
    if community:
        f = f[resolve_community(f, community)[0]]
    if ptype:
        f = f[f["property_type"] == ptype]
    if beds is not None:
        f = f[f["bedrooms"] == beds]
    if len(f) < get_settings().min_comparables:
        return ToolResult(False, limitations=[f"Only {len(f)} comparable rental contracts in the last 24 months."])
    e = ledger.add(
        agent,
        "record",
        "Median annual rent of comparable contracts (24 months)",
        float(f["annual_amount_aed"].median()),
        "AED",
        market.RENTS_SOURCE,
        period=_period(f["start_date"]),
        sample_size=len(f),
        dataset_version=r.version,
    )
    return ToolResult(True, {"evidence": [e.id], "value": e.value, "n": len(f)})


def finance_evidence(
    ledger: Ledger, agent: str, price: float, rent: float, price_kind: str, rent_kind: str
) -> ToolResult:
    a_vac = ledger.add(agent, "assumption", "Vacancy rate (default)", DEFAULT_VACANCY * 100, "%", "PropIntel default")
    a_mgmt = ledger.add(
        agent,
        "assumption",
        "Management fee, share of rent collected (default)",
        DEFAULT_MANAGEMENT * 100,
        "%",
        "PropIntel default",
    )
    try:
        res = analyse(
            InvestmentInputs(
                purchase_price_aed=price,
                annual_rent_aed=rent,
                vacancy_rate=DEFAULT_VACANCY,
                management_fee_rate=DEFAULT_MANAGEMENT,
            )
        )
    except InputError as exc:
        return ToolResult(False, limitations=[str(exc)])
    src = "PropIntel finance engine (deterministic)"
    ids = [a_vac.id, a_mgmt.id]
    for label, value, unit, formula in (
        ("Gross rental yield", res.gross_yield_pct, "%", "annual rent / purchase price x 100"),
        (
            "Net rental yield",
            res.net_yield_pct,
            "%",
            "(rent collected after vacancy - operating expenses) / total acquisition cost x 100",
        ),
        ("Annual cash flow before financing", res.annual_cash_flow_aed, "AED", "rent collected - operating expenses"),
        ("Monthly cash flow", res.monthly_cash_flow_aed, "AED", "annual cash flow / 12"),
    ):
        ids.append(
            ledger.add(
                agent,
                "calculated",
                label,
                round(value, 2),
                unit,
                src,
                formula=formula,
                note=f"price: {price_kind}; rent: {rent_kind}",
            ).id
        )
    limitations = [
        "Service charges, maintenance and purchase costs were not given, so they are set to zero: the net yield and "
        "cash flow are overstated until they are entered.",
    ]
    return ToolResult(
        True, {"evidence": ids, "gross_yield_pct": res.gross_yield_pct, "net_yield_pct": res.net_yield_pct}, limitations
    )


def trend_evidence(ledger: Ledger, agent: str, community: str | None, years: int = 3) -> ToolResult:
    s = market.sales()
    if s is None:
        return ToolResult(False, limitations=["No DLD transactions imported, so there is no price history."])
    f = s.frame
    label = "Dubai (all communities)"
    if community:
        f = f[resolve_community(f, community)[0]]
        label = community
    if f.empty:
        return ToolResult(False, limitations=[f"No recorded sales for {label}."])
    end = f["transaction_date"].max()
    first = f[f["transaction_date"].dt.year == end.year - years]
    last = f[f["transaction_date"] > end - pd.DateOffset(months=12)]
    minimum = get_settings().min_sample_size
    if len(first) < minimum or len(last) < minimum:
        return ToolResult(
            False,
            limitations=[
                f"{label}: too few sales in {end.year - years} or the last 12 months "
                f"to compare prices (minimum {minimum} each)."
            ],
        )
    src = market.SALES_SOURCE
    e0 = ledger.add(
        agent,
        "record",
        f"Median price per sq ft, {label}, {end.year - years}",
        float(first["price_per_sqft"].median()),
        "AED/sqft",
        src,
        period=str(end.year - years),
        sample_size=len(first),
        dataset_version=s.version,
    )
    e1 = ledger.add(
        agent,
        "record",
        f"Median price per sq ft, {label}, last 12 months",
        float(last["price_per_sqft"].median()),
        "AED/sqft",
        src,
        period=_period(last["transaction_date"]),
        sample_size=len(last),
        dataset_version=s.version,
    )
    change = (e1.value / e0.value - 1) * 100
    e2 = ledger.add(
        agent,
        "calculated",
        f"Change in median price per sq ft, {label}",
        round(change, 2),
        "%",
        "PropIntel calculation",
        formula=f"{e1.id} / {e0.id} - 1",
    )
    vol = (len(last) / len(first) - 1) * 100
    e3 = ledger.add(
        agent,
        "calculated",
        f"Change in yearly sales volume, {label}",
        round(vol, 2),
        "%",
        "PropIntel calculation",
        formula="sales in the last 12 months / sales in the base year - 1",
        note=f"{len(first)} sales then, {len(last)} now",
    )
    return ToolResult(
        True,
        {
            "evidence": [e0.id, e1.id, e2.id, e3.id],
            "price_change_pct": change,
            "base_year": end.year - years,
            "end_year": end.year,
        },
    )


def cpi_evidence(
    ledger: Ledger, agent: str, base_year: int | None, end_year: int | None, span_years: int | None = None
) -> ToolResult:
    """UAE CPI at two years. Without explicit years, the span asked for ("last 10 years"), else the last three."""
    out = economics.series()
    uae = next((s for s in out["series"] if s["key"] == "world_bank_fp_cpi_totl"), None)
    if uae is None:
        return ToolResult(False, limitations=["No CPI series imported."])
    values = {p["period"]: p["value"] for p in uae["points"]}
    years = sorted(values)
    end = str(end_year) if end_year and str(end_year) in values else years[-1]
    if base_year and str(base_year) in values:
        start = str(base_year)
    elif span_years and str(int(end) - span_years) in values:
        start = str(int(end) - span_years)
    else:
        start = years[max(0, years.index(end) - (span_years or 3))]
    e0 = ledger.add(
        agent,
        "record",
        f"UAE CPI {start}",
        values[start],
        "index",
        uae["source"],
        period=start,
        dataset_version=uae["dataset_version"],
        note="base 2010=100",
    )
    e1 = ledger.add(
        agent,
        "record",
        f"UAE CPI {end}",
        values[end],
        "index",
        uae["source"],
        period=end,
        dataset_version=uae["dataset_version"],
        note="base 2010=100",
    )
    e2 = ledger.add(
        agent,
        "calculated",
        f"UAE consumer price change {start} to {end}",
        round((values[end] / values[start] - 1) * 100, 2),
        "%",
        "PropIntel calculation",
        formula=f"{e1.id} / {e0.id} - 1",
    )
    limitations = [economics.NOTE]
    if end_year and str(end_year) not in values:
        limitations.append(f"The UAE CPI series ends in {years[-1]}, so {end_year} prices are compared with {end}.")
    return ToolResult(
        True, {"evidence": [e0.id, e1.id, e2.id], "cpi_change_pct": e2.value, "start": start, "end": end}, limitations
    )
