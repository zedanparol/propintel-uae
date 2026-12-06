"""The shared fixture file must match the engine exactly. The front-end test reads
the same file, so passing both proves front-end/back-end parity."""

from __future__ import annotations

import json
import math
from pathlib import Path

from app.services.finance import FinancingInputs, InvestmentInputs, analyse

FIXTURES = Path(__file__).resolve().parents[3] / "shared" / "fixtures" / "finance_cases.json"


def _close(a: object, b: object, rel: float, abs_: float, path: str) -> None:
    if isinstance(b, dict):
        assert isinstance(a, dict) and a.keys() == b.keys(), path
        for k in b:
            _close(a[k], b[k], rel, abs_, f"{path}.{k}")
    elif isinstance(b, list):
        assert isinstance(a, list) and len(a) == len(b), path
        for i, (x, y) in enumerate(zip(a, b, strict=True)):
            _close(x, y, rel, abs_, f"{path}[{i}]")
    elif isinstance(b, float | int) and not isinstance(b, bool):
        assert isinstance(a, float | int), path
        assert math.isclose(a, b, rel_tol=rel, abs_tol=abs_), f"{path}: {a} != {b}"
    else:
        assert a == b, path


def test_fixture_file_matches_engine() -> None:
    data = json.loads(FIXTURES.read_text(encoding="utf-8"))
    tol = data["tolerance"]
    assert len(data["cases"]) >= 5
    for case in data["cases"]:
        spec = dict(case["inputs"])
        fin = spec.get("financing")
        inputs = InvestmentInputs(**{**spec, "financing": FinancingInputs(**fin) if fin else None})
        _close(analyse(inputs).to_dict(), case["expected"], tol["relative"], tol["absolute_aed"], case["name"])
