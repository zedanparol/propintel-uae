"""AI evaluation of the analyst (brief section 15), on SYNTHETIC records in a temporary data
folder and the offline provider (no API key, deterministic):
uses retrieved data, unsupported questions, insufficient data, conflicting evidence,
hallucination resistance, correct numbers, source attribution, timeouts."""

from __future__ import annotations

import time
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.agents import graph, tools
from app.agents.evidence import Ledger
from app.agents.llm import OfflineProvider
from app.core.config import get_settings
from app.main import app
from app.pipelines.run import ingest_file
from app.services import market
from app.services.finance import InvestmentInputs, analyse
from tests.unit.test_dubai_data_layouts import _dd_rent, _dd_sale


@pytest.fixture
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("MODEL_DIR", str(tmp_path / "models"))
    get_settings.cache_clear()
    market._read.cache_clear()
    yield tmp_path / "data"
    get_settings.cache_clear()
    market._read.cache_clear()


@pytest.fixture
def with_records(data_dir: Path, tmp_path: Path) -> Path:
    sales = [_dd_sale(i) for i in range(40)]  # "Synthetic Area One", master project "Synthetic Master"
    rents = [_dd_rent(i, ejari_property_sub_type_en="1 bed room+hall") for i in range(35)]
    pd.DataFrame(sales).to_csv(tmp_path / "s.csv", index=False)
    pd.DataFrame(rents).to_csv(tmp_path / "r.csv", index=False)
    ingest_file("sales", tmp_path / "s.csv", source_key="dubai_data_dld", data_dir=data_dir)
    ingest_file("rents", tmp_path / "r.csv", source_key="dubai_data_dld", data_dir=data_dir)
    market._read.cache_clear()
    return data_dir


def _numbers_are_evidence(report: dict) -> None:
    from app.agents.evidence import Ledger as L
    from app.agents.evidence import grounded_values, ungrounded

    ledger = L()
    ledger.items = [_to_ev(e) for e in report["evidence"]]
    allowed = grounded_values(ledger, report["question"])
    for sentence in report["answer"] + [s for f in report["findings"] for s in [f["headline"], *f["details"]] if s]:
        assert not ungrounded(sentence, allowed), sentence


def _to_ev(e: dict):
    from app.agents.evidence import Evidence

    return Evidence(**{k: v for k, v in e.items() if k != "kind_label"})


def test_unsupported_question_is_refused_without_tools(data_dir: Path) -> None:
    r = graph.run("What will bitcoin be worth next year?")
    assert r["status"] == "unsupported" and r["evidence"] == []
    assert [t["node"] for t in r["how_it_was_reached"]] == ["understand", "plan", "report"]


def test_insufficient_data_is_said_not_invented(data_dir: Path) -> None:
    r = graph.run("Estimate the market value of a 2-bedroom apartment of 1,200 square feet in Business Bay.")
    assert r["status"] == "insufficient_data"
    assert not any(e["kind"] in ("record", "estimate") for e in r["evidence"])
    assert any("No valuation model" in limitation or "No DLD" in limitation for limitation in r["limitations"])


def test_agents_use_retrieved_records_with_sources(with_records: Path) -> None:
    r = graph.run("Analyse the property market and rental yield in Synthetic Master for a price of AED 1,000,000.")
    assert r["status"] == "answered"
    sales = next(e for e in r["evidence"] if e["label"].startswith("Market sales"))
    assert sales["value"] == 40 and sales["kind"] == "record" and sales["sample_size"] == 40
    assert all(e["source"] for e in r["evidence"])  # every figure says where it came from
    records = [e for e in r["evidence"] if e["kind"] == "record"]
    assert all(e["dataset_version"] and e["period"] for e in records)
    _numbers_are_evidence(r)


def test_yield_figures_equal_the_finance_engine(data_dir: Path) -> None:
    r = graph.run("Analyse rental yield for a property costing AED 1.4 million with rent of AED 90,000.")
    expected = analyse(InvestmentInputs(1_400_000, 90_000, vacancy_rate=0.05, management_fee_rate=0.05))
    ev = {e["label"]: e for e in r["evidence"]}
    assert ev["Gross rental yield"]["value"] == pytest.approx(round(expected.gross_yield_pct, 2))
    assert ev["Net rental yield"]["value"] == pytest.approx(round(expected.net_yield_pct, 2))
    assert ev["Gross rental yield"]["kind"] == "calculated" and ev["Vacancy rate (default)"]["kind"] == "assumption"
    assert ev["Annual rent (from the question)"]["kind"] == "assumption"


class InventingLLM(OfflineProvider):
    def summarise(self, question, findings, ledger, limitations):  # noqa: ANN001
        return ["Prices will rise 37.5% next year.", "Gross yield is as shown in the evidence."]


def test_invented_numbers_are_removed(data_dir: Path) -> None:
    r = graph.run(
        "Analyse rental yield for a property costing AED 1.4 million with rent of AED 90,000.", InventingLLM()
    )
    assert "Prices will rise 37.5% next year." not in r["answer"]
    removed = r["removed_unsupported_sentences"]
    assert removed and removed[0]["ungrounded_numbers"] == [37.5]


def test_conflict_between_estimate_and_comparables_is_flagged() -> None:
    ledger = Ledger()
    est = ledger.add("valuation", "estimate", "Estimated price per sq ft", 2000.0, "AED/sqft", "model")
    comp = ledger.add(
        "valuation", "record", "Median price per sq ft of comparable sales (24 months)", 1400.0, "AED/sqft", "DLD"
    )
    out = graph.resolve({"ledger": ledger, "conflicts": []})
    assert out["conflicts"] and out["conflicts"][0]["between"] == [est.id, comp.id]
    gap = ledger.by_id()[out["conflicts"][0]["gap_evidence"]]
    assert gap.kind == "calculated" and gap.value == pytest.approx(42.86, abs=0.01)


def test_a_slow_agent_times_out_and_the_run_still_finishes(data_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENT_TIMEOUT_SECONDS", "0.3")
    get_settings.cache_clear()

    def slow(*args, **kwargs):  # noqa: ANN002, ANN003
        time.sleep(1.0)

    monkeypatch.setattr(tools, "trend_evidence", slow)
    r = graph.run("Show me the historical change in median price per square foot.")
    statuses = {t["node"]: t["status"] for t in r["how_it_was_reached"]}
    assert statuses["market"] == "timed_out" and statuses["report"] == "done"
    assert any("timed out" in limitation for limitation in r["limitations"])


def test_chat_endpoint_returns_and_stores_the_report(data_dir: Path) -> None:
    client = TestClient(app)
    r = client.post(
        "/api/v1/ai/chat", json={"question": "Analyse rental yield for AED 2,000,000 with rent of AED 100,000"}
    )
    assert r.status_code == 200
    body = r.json()
    assert body["llm"]["provider"] == "offline" and body["llm"]["cost_usd"] == 0
    stored = client.get(f"/api/v1/ai/analyses/{body['run_id']}")
    assert stored.status_code == 200 and stored.json()["question"] == body["question"]
    assert client.get("/api/v1/ai/analyses/not-a-real-id").status_code == 404
