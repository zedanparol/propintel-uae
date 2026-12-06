"""Buildings API on SYNTHETIC footprints in a temporary data folder."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import app
from app.pipelines.run import ingest_file
from app.services import buildings as service
from tests.unit.test_buildings_map import _write


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    data = tmp_path / "data"
    ingest_file(
        "buildings",
        _write(tmp_path / "b.parquet"),
        source_key="overture_buildings",
        retrieval_method="download",
        data_dir=data,
    )
    monkeypatch.setattr(service, "get_settings", lambda: Settings(data_dir=data))
    service._cached.cache_clear()
    return TestClient(app)


def test_building_lookup_labels_height_basis_and_availability(client: TestClient) -> None:
    r = client.get("/api/v1/buildings/syn-b")
    assert r.status_code == 200
    body = r.json()
    assert body["height_basis"] == "estimated_from_floors" and body["render_height_m"] == 32.0
    assert "Not a measurement" in body["height_basis_text"]
    assert body["records_status"] == "not_loaded" and body["records"] is None
    assert "No licensed listings source" in body["availability"]


def test_unknown_building_is_404(client: TestClient) -> None:
    r = client.get("/api/v1/buildings/nope")
    assert r.status_code == 404 and r.json()["error"]["code"]


def test_search_by_english_and_arabic_name(client: TestClient) -> None:
    assert [h["id"] for h in client.get("/api/v1/buildings/search", params={"q": "synthetic"}).json()["results"]] == [
        "syn-a"
    ]
    assert [h["id"] for h in client.get("/api/v1/buildings/search", params={"q": "تجريبي"}).json()["results"]] == [
        "syn-c"
    ]
