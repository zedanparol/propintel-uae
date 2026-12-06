"""LLM provider abstraction. The LLM only writes wording; it never computes or supplies figures.

- OfflineProvider (default, no key): a deterministic summary built from the evidence.
- OpenAIProvider (LLM_PROVIDER=openai with OPENAI_API_KEY): asks the model for a short
  summary that cites evidence ids, as structured JSON.

Whatever the provider writes is checked by the graph's validator: a sentence with a number
that is not in the evidence or the question is removed. Token use and cost are recorded.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from app.agents.evidence import Ledger
from app.core.config import get_settings


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    calls: int = 0

    @property
    def cost_usd(self) -> float:
        s = get_settings()
        return round(
            self.input_tokens / 1e6 * s.llm_price_input_per_m + self.output_tokens / 1e6 * s.llm_price_output_per_m, 6
        )


@dataclass
class OfflineProvider:
    name: str = "offline"
    model: str = "rules-and-templates"
    usage: Usage = field(default_factory=Usage)

    def summarise(self, question: str, findings: list[dict], ledger: Ledger, limitations: list[str]) -> list[str]:
        sentences = []
        for f in findings:
            if f.get("headline"):
                sentences.append(f["headline"])
        if not sentences:
            sentences.append(
                "The imported data could not answer this question with figures; the limitations below say what is "
                "missing."
            )
        elif limitations:
            sentences.append("Read the limitations before relying on these figures.")
        return sentences


@dataclass
class OpenAIProvider:
    model: str
    name: str = "openai"
    usage: Usage = field(default_factory=Usage)

    def summarise(self, question: str, findings: list[dict], ledger: Ledger, limitations: list[str]) -> list[str]:
        from openai import OpenAI

        s = get_settings()
        client = OpenAI(
            api_key=s.openai_api_key.get_secret_value(),
            base_url=s.openai_base_url,
            timeout=s.llm_timeout_seconds,
            max_retries=s.llm_max_retries,
        )
        evidence = [e.to_dict() for e in ledger.items]
        prompt = (
            "You are a careful Dubai property analyst. Write at most 5 short sentences answering the question, "
            "using ONLY the evidence given. Cite evidence ids in square brackets, e.g. [E3]. Use numbers exactly as "
            "they appear in the evidence; never compute or invent a figure. Say plainly when evidence is missing. "
            "Do not give financial advice or promise returns.\n\n"
            f"Question: {question}\nFindings: {json.dumps(findings, default=str)}\n"
            f"Evidence: {json.dumps(evidence, default=str)}\nLimitations: {json.dumps(limitations)}"
        )
        response = client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": "summary",
                    "schema": {
                        "type": "object",
                        "properties": {"sentences": {"type": "array", "items": {"type": "string"}}},
                        "required": ["sentences"],
                        "additionalProperties": False,
                    },
                    "strict": True,
                },
            },
        )
        if response.usage:
            self.usage.input_tokens += response.usage.prompt_tokens
            self.usage.output_tokens += response.usage.completion_tokens
        self.usage.calls += 1
        return json.loads(response.choices[0].message.content)["sentences"]


def provider() -> OfflineProvider | OpenAIProvider:
    s = get_settings()
    if s.openai_enabled:
        return OpenAIProvider(model=s.llm_model)
    return OfflineProvider()
