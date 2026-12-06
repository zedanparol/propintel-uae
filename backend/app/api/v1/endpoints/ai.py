"""The AI property analyst: POST /api/v1/ai/chat runs the five-agent LangGraph workflow."""

from __future__ import annotations

import json
import re
from pathlib import Path

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from app.agents.graph import run
from app.core.config import get_settings
from app.core.errors import NotFoundError

router = APIRouter(prefix="/ai", tags=["ai"])


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(..., min_length=3, max_length=1000)


@router.post("/chat")
def chat(body: ChatRequest) -> dict:
    return run(body.question)


@router.get("/analyses/{run_id}")
def get_analysis(run_id: str) -> dict:
    if not re.fullmatch(r"[0-9a-f-]{36}", run_id):
        raise NotFoundError("Analysis not found.")
    path = Path(get_settings().data_dir) / "analyses" / f"{run_id}.json"
    if not path.exists():
        raise NotFoundError("Analysis not found.")
    return json.loads(path.read_text(encoding="utf-8"))
