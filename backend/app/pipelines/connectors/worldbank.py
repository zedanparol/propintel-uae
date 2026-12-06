"""World Bank Indicators API v2 connector (documented, public, no key).

Docs: https://datahelpdesk.worldbank.org/knowledgebase/articles/889392
Each fetch saves the API responses unchanged inside one raw JSON file, which is
then registered with provenance like any other raw file."""

from __future__ import annotations

import json
import tempfile
from datetime import UTC, datetime
from pathlib import Path

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.pipelines.files import RawFile, register_raw_file

API = "https://api.worldbank.org/v2"
USER_AGENT = "PropIntel-UAE/0.1 (open-data ingestion)"
CONNECTOR_VERSION = "worldbank-connector/1"

INDICATORS: dict[str, str] = {
    "FP.CPI.TOTL": "Consumer price index (2010 = 100)",
    "FP.CPI.TOTL.ZG": "Inflation, consumer prices (annual %)",
    "NY.GDP.MKTP.CD": "GDP (current US$)",
    "NY.GDP.MKTP.KD.ZG": "GDP growth (annual %)",
    "SP.POP.TOTL": "Population, total",
}


@retry(
    retry=retry_if_exception_type((httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError)),
    stop=stop_after_attempt(4),
    wait=wait_exponential(multiplier=2, max=30),
    reraise=True,
)
def _get(client: httpx.Client, url: str) -> object:
    r = client.get(url)
    if r.status_code >= 500:
        r.raise_for_status()
    r.raise_for_status()
    return r.json()


def fetch(country: str = "ARE", indicators: dict[str, str] | None = None, data_dir: Path | None = None) -> RawFile:
    indicators = indicators or INDICATORS
    retrieved = datetime.now(UTC)
    payload: dict[str, object] = {
        "connector": CONNECTOR_VERSION,
        "retrieved_at": retrieved.isoformat(timespec="seconds"),
        "country": country,
        "responses": [],
        "metadata": [],
    }
    with httpx.Client(timeout=60, headers={"User-Agent": USER_AGENT}) as client:
        for code in indicators:
            url = f"{API}/country/{country}/indicator/{code}?format=json&per_page=500"
            payload["responses"].append({"indicator": code, "url": url, "body": _get(client, url)})  # type: ignore[union-attr]
            meta_url = f"{API}/indicator/{code}?format=json"
            payload["metadata"].append({"indicator": code, "url": meta_url, "body": _get(client, meta_url)})  # type: ignore[union-attr]

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / f"worldbank_{country}_indicators.json"
        path.write_text(json.dumps(payload, indent=1), encoding="utf-8")
        return register_raw_file(
            path,
            source_key="world_bank",
            dataset="worldbank",
            retrieval_method="download",
            retrieved_at=retrieved,
            source_url=f"{API}/country/{country}/indicator/",
            licence="CC BY 4.0",
            notes=f"Indicators: {', '.join(indicators)}",
            data_dir=data_dir,
        )
