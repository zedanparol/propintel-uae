"""The analyst workflow (LangGraph): understand -> plan -> agents -> validate -> resolve ->
strategist -> report -> store.

Every node runs under a time limit and is traced (start, duration, status, error). Tool
calls that raise unexpectedly are retried up to `llm_max_retries` times; a tool that has
no data is not an error, it returns a limitation. Agents write sentences only from
evidence; the validate node removes any sentence whose numbers are not grounded.
"""

from __future__ import annotations

import concurrent.futures
import json
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.agents import tools
from app.agents.evidence import KIND_LABEL, Ledger, grounded_values, ungrounded
from app.agents.intent import Intent, parse
from app.agents.llm import provider
from app.core.config import get_settings

AGENTS = ("research", "valuation", "rental", "market")
CONFLICT_THRESHOLD_PCT = 25.0


class AnalystState(TypedDict, total=False):
    run_id: str
    question: str
    intent: Intent
    plan: list[str]
    ledger: Ledger
    findings: list[dict]
    limitations: list[str]
    conflicts: list[dict]
    removed: list[dict]
    trace: list[dict]
    summary: list[str]
    report: dict
    llm: Any


def _call(fn: Callable, *args: Any) -> tools.ToolResult:
    """Run a tool, retrying unexpected errors; data gaps come back as limitations, not exceptions."""
    retries = get_settings().llm_max_retries
    for attempt in range(retries + 1):
        try:
            return fn(*args)
        except Exception as exc:  # a broken tool must not break the whole analysis
            if attempt == retries:
                return tools.ToolResult(False, limitations=[f"Tool {fn.__name__} failed: {type(exc).__name__}"])
    raise AssertionError("unreachable")


def traced(name: str, fn: Callable[[AnalystState], dict]) -> Callable[[AnalystState], dict]:
    def node(state: AnalystState) -> dict:
        started = time.perf_counter()
        entry = {"node": name, "started_at": datetime.now(UTC).isoformat(timespec="seconds")}
        timeout = get_settings().agent_timeout_seconds
        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                update = pool.submit(fn, state).result(timeout=timeout)
            entry["status"] = update.pop("_status", "done")
        except concurrent.futures.TimeoutError:
            update = {"limitations": [*state.get("limitations", []), f"The {name} step timed out after {timeout:g} s."]}
            entry["status"] = "timed_out"
        except Exception as exc:
            update = {"limitations": [*state.get("limitations", []), f"The {name} step failed ({type(exc).__name__})."]}
            entry["status"] = "failed"
            entry["error"] = f"{type(exc).__name__}: {exc}"
        entry["duration_ms"] = round((time.perf_counter() - started) * 1000, 1)
        update["trace"] = [*state.get("trace", []), entry]
        return update

    return node


def _finding(
    state: AnalystState,
    agent: str,
    headline: str | None,
    details: list[str],
    evidence: list[str],
    limitations: list[str],
) -> dict:
    findings = [
        *state.get("findings", []),
        {"agent": agent, "headline": headline, "details": details, "evidence": evidence},
    ]
    return {"findings": findings, "limitations": [*state.get("limitations", []), *limitations]}


def _ev(state: AnalystState, eid: str) -> str:
    e = state["ledger"].by_id()[eid]
    return f"{e.display()} [{eid}]"


# ---------- nodes ----------


def understand(state: AnalystState) -> dict:
    intent = parse(state["question"])
    return {"intent": intent, "ledger": Ledger(), "findings": [], "limitations": [], "conflicts": [], "removed": []}


def plan(state: AnalystState) -> dict:
    intent = state["intent"]
    if not intent.supported:
        return {"plan": [], "_status": "unsupported"}
    return {"plan": [a for a in AGENTS if a in intent.analyses]}


def research(state: AnalystState) -> dict:
    if "research" not in state["plan"]:
        return {"_status": "skipped"}
    intent, ledger = state["intent"], state["ledger"]
    names = intent.communities or [None]
    details, ids, limits = [], [], []
    for name in names:
        r = _call(tools.community_evidence, ledger, "research", name, intent.years or 3)
        limits += r.limitations
        if r.ok:
            ev = r.data["evidence"]
            ids += ev
            parts = [f"{r.data['community']}: {_ev(state, ev[0])} market sales ({r.data['period']})"]
            parts += [f"{ledger.by_id()[e].label.split(',')[0].lower()} {_ev(state, e)}" for e in ev[1:]]
            details.append("; ".join(parts) + ".")
    headline = details[0] if details else None
    return _finding(state, "Property research agent", headline, details[1:], ids, limits)


def valuation_agent(state: AnalystState) -> dict:
    if "valuation" not in state["plan"]:
        return {"_status": "skipped"}
    intent, ledger = state["intent"], state["ledger"]
    if not intent.communities or not intent.size_sqft:
        return _finding(
            state,
            "Property valuation agent",
            None,
            [],
            [],
            ["A valuation needs a community and a size (for example '1,200 sq ft in Business Bay')."],
        )
    community = intent.communities[0]
    ptype = intent.property_type or "Unit"
    r = _call(tools.valuation_evidence, ledger, "valuation", community, ptype, intent.bedrooms, intent.size_sqft)
    if not r.ok:
        return _finding(state, "Property valuation agent", None, [], [], r.limitations)
    ids = list(r.data["evidence"])
    headline = (
        f"Model estimate for {community}: {_ev(state, ids[0])}, {_ev(state, ids[1])} "
        f"(reliability {r.data['reliability']}, {r.data['comparable_sales']} comparable sales)."
    )
    details = (
        [f"Range: {_ev(state, ids[2])} to {_ev(state, ids[3])}."]
        if len(ids) == 4
        else ["No range is shown: the model's measured accuracy did not justify one."]
    )
    details += [f"{f['factor']} {f['direction']} the estimate." for f in r.data["main_factors"][:3]]
    comp = _call(tools.comparable_ppsf, ledger, "valuation", community, ptype, intent.bedrooms)
    if comp.ok:
        ids += comp.data["evidence"]
        details.append(f"Comparable sales: {_ev(state, comp.data['evidence'][0])} median over {comp.data['n']} sales.")
    return _finding(state, "Property valuation agent", headline, details, ids, comp.limitations)


def rental(state: AnalystState) -> dict:
    if "rental" not in state["plan"]:
        return {"_status": "skipped"}
    intent, ledger = state["intent"], state["ledger"]
    findings_out, limits, ids = [], [], []
    communities = intent.communities or [None]
    for community in communities:
        rent, rent_kind = intent.annual_rent_aed, "user-defined"
        if rent:
            ids.append(
                ledger.add("rental", "assumption", "Annual rent (from the question)", rent, "AED", "User input").id
            )
        else:
            cr = _call(tools.comparable_rent, ledger, "rental", community, intent.property_type, intent.bedrooms)
            limits += cr.limitations
            if cr.ok:
                rent, rent_kind = cr.data["value"], "median of comparable registered rents"
                ids += cr.data["evidence"]
        price, price_kind = intent.price_aed, "user-defined"
        if price:
            ids.append(
                ledger.add("rental", "assumption", "Purchase price (from the question)", price, "AED", "User input").id
            )
        else:
            est = next((e for e in ledger.items if e.label == "Estimated market value"), None)
            if est:
                price, price_kind = est.value, f"model estimate {est.id}"
        if not rent or not price:
            missing = [x for x, v in (("annual rent", rent), ("purchase price", price)) if not v]
            limits.append(
                f"Yield for {community or 'this property'} needs {' and '.join(missing)}: not found in the "
                "imported records or the question."
            )
            continue
        fr = _call(tools.finance_evidence, ledger, "rental", price, rent, price_kind, rent_kind)
        limits += fr.limitations
        if fr.ok:
            ev = fr.data["evidence"]
            ids += ev
            findings_out.append(
                f"{community or 'This property'}: gross yield {_ev(state, ev[2])}, net yield "
                f"{_ev(state, ev[3])}, monthly cash flow before financing {_ev(state, ev[5])}."
            )
    headline = findings_out[0] if findings_out else None
    return _finding(state, "Rental analysis agent", headline, findings_out[1:], ids, limits)


def market_agent(state: AnalystState) -> dict:
    if "market" not in state["plan"]:
        return {"_status": "skipped"}
    intent, ledger = state["intent"], state["ledger"]
    years = intent.years or 3
    details, ids, limits = [], [], []
    base_year = end_year = None
    for community in intent.communities or [None]:
        t = _call(tools.trend_evidence, ledger, "market", community, years)
        limits += t.limitations
        if t.ok:
            ev = t.data["evidence"]
            ids += ev
            base_year, end_year = t.data["base_year"], t.data["end_year"]
            details.append(
                f"{community or 'Dubai'}: median price per sq ft went from {_ev(state, ev[0])} to "
                f"{_ev(state, ev[1])}, a change of {_ev(state, ev[2])}; yearly sales volume changed by "
                f"{_ev(state, ev[3])}."
            )
    c = _call(tools.cpi_evidence, ledger, "market", base_year, end_year, intent.years)
    limits += c.limitations
    if c.ok:
        ev = c.data["evidence"]
        ids += ev
        details.append(
            f"Consumer prices (UAE CPI) changed by {_ev(state, ev[2])} from {c.data['start']} to "
            f"{c.data['end']}; this is general inflation, not a property price index."
        )
    headline = details[0] if details else None
    return _finding(state, "Market intelligence agent", headline, details[1:], ids, limits)


def validate(state: AnalystState) -> dict:
    """Remove sentences whose numbers are not in the evidence or the question."""
    allowed = grounded_values(state["ledger"], state["question"])
    removed = list(state.get("removed", []))
    cleaned = []
    for f in state.get("findings", []):
        keep = []
        for sentence in [f["headline"], *f["details"]]:
            if not sentence:
                continue
            bad = ungrounded(sentence, allowed)
            if bad:
                removed.append({"agent": f["agent"], "sentence": sentence, "ungrounded_numbers": bad})
            else:
                keep.append(sentence)
        cleaned.append({**f, "headline": keep[0] if keep else None, "details": keep[1:]})
    return {"findings": cleaned, "removed": removed}


def resolve(state: AnalystState) -> dict:
    ledger = state["ledger"].by_id()
    conflicts = list(state.get("conflicts", []))
    est = next((e for e in ledger.values() if e.label == "Estimated price per sq ft"), None)
    comp = next((e for e in ledger.values() if e.label.startswith("Median price per sq ft of comparable")), None)
    if est and comp and est.value and comp.value:
        gap = (est.value / comp.value - 1) * 100
        if abs(gap) > CONFLICT_THRESHOLD_PCT:
            e = state["ledger"].add(
                "validation",
                "calculated",
                "Gap between model estimate and comparable median",
                round(gap, 2),
                "%",
                "PropIntel calculation",
                formula=f"{est.id} / {comp.id} - 1",
            )
            conflicts.append(
                {
                    "between": [est.id, comp.id],
                    "gap_evidence": e.id,
                    "resolution": "Both are shown. The comparable median is a record; the estimate is a "
                    "model output. Trust the estimate less until the gap is explained.",
                }
            )
    return {"conflicts": conflicts}


def strategist(state: AnalystState) -> dict:
    intent = state["intent"]
    llm = state.get("llm") or provider()
    findings = [f for f in state.get("findings", []) if f["headline"]]
    summary = llm.summarise(state["question"], findings, state["ledger"], state.get("limitations", []))
    allowed = grounded_values(state["ledger"], state["question"])
    removed = list(state.get("removed", []))
    kept = []
    for sentence in summary:
        bad = ungrounded(sentence, allowed)
        if bad:
            removed.append({"agent": "Investment strategist agent", "sentence": sentence, "ungrounded_numbers": bad})
        else:
            kept.append(sentence)
    criteria = []
    if intent.min_yield_pct is not None:
        gross = next((e for e in state["ledger"].items if e.label == "Gross rental yield"), None)
        if gross:
            verdict = "meets" if gross.value >= intent.min_yield_pct else "does not meet"
            criteria.append(
                f"Gross yield {gross.display()} [{gross.id}] {verdict} your minimum of {intent.min_yield_pct:g}%."
            )
        else:
            criteria.append("Your yield criterion could not be checked: no yield could be calculated.")
    return {"summary": kept, "removed": removed, "report": {"criteria": criteria}}


def report(state: AnalystState) -> dict:
    intent = state["intent"]
    llm = state.get("llm") or provider()
    if not intent.supported:
        body = {
            "status": "unsupported",
            "answer": [intent.reason],
            "findings": [],
            "evidence": [],
            "limitations": [],
            "conflicts": [],
            "criteria": [],
        }
    else:
        ledger = state["ledger"]
        body = {
            "status": "answered" if any(f["headline"] for f in state.get("findings", [])) else "insufficient_data",
            "answer": state.get("summary", []),
            "criteria": state.get("report", {}).get("criteria", []),
            "findings": state.get("findings", []),
            "evidence": [{**e.to_dict(), "kind_label": KIND_LABEL[e.kind]} for e in ledger.items],
            "evidence_kinds": {k: v for k, v in KIND_LABEL.items()},
            "limitations": list(dict.fromkeys(state.get("limitations", []))),
            "conflicts": state.get("conflicts", []),
        }
    body.update(
        {
            "run_id": state["run_id"],
            "question": state["question"],
            "intent": intent.to_dict(),
            "plan": state.get("plan", []),
            "removed_unsupported_sentences": state.get("removed", []),
            "how_it_was_reached": state.get("trace", []),
            "llm": {
                "provider": llm.name,
                "model": llm.model,
                "calls": llm.usage.calls,
                "input_tokens": llm.usage.input_tokens,
                "output_tokens": llm.usage.output_tokens,
                "cost_usd": llm.usage.cost_usd,
            },
            "disclaimer": "Informational analysis of past registered records and model estimates; not financial "
            "advice, not an official valuation, and no promise of returns.",
        }
    )
    return {"report": body}


def store(state: AnalystState) -> dict:
    folder = Path(get_settings().data_dir) / "analyses"
    folder.mkdir(parents=True, exist_ok=True)
    rep = state["report"]
    rep["how_it_was_reached"] = state.get("trace", [])
    (folder / f"{state['run_id']}.json").write_text(json.dumps(rep, indent=1, default=str), encoding="utf-8")
    return {}


def build() -> Any:
    g = StateGraph(AnalystState)
    steps = [
        ("understand", understand),
        ("plan", plan),
        ("research", research),
        ("valuation", valuation_agent),
        ("rental", rental),
        ("market", market_agent),
        ("validate", validate),
        ("resolve", resolve),
        ("strategist", strategist),
        ("report", report),
        ("store", store),
    ]
    for name, fn in steps:
        g.add_node(name, traced(name, fn))
    g.add_edge(START, "understand")
    g.add_edge("understand", "plan")
    g.add_conditional_edges(
        "plan",
        lambda s: "research" if s["intent"].supported else "report",
        {"research": "research", "report": "report"},
    )
    for a, b in (
        ("research", "valuation"),
        ("valuation", "rental"),
        ("rental", "market"),
        ("market", "validate"),
        ("validate", "resolve"),
        ("resolve", "strategist"),
        ("strategist", "report"),
        ("report", "store"),
    ):
        g.add_edge(a, b)
    g.add_edge("store", END)
    return g.compile()


_GRAPH = None


def run(question: str, llm: Any = None) -> dict:
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = build()
    state = _GRAPH.invoke({"run_id": str(uuid.uuid4()), "question": question, "trace": [], "llm": llm})
    return state["report"]
