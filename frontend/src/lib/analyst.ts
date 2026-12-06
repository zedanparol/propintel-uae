/* The AI analyst API (backend/app/api/v1/endpoints/ai.py, app/agents/graph.py). */

import { API } from "@/lib/api";
import { aed } from "@/lib/communities";

export type EvidenceKind = "record" | "estimate" | "calculated" | "assumption" | "interpretation";

export interface Evidence {
  id: string;
  kind: EvidenceKind;
  kind_label: string;
  label: string;
  value: number | null;
  unit: string;
  source: string;
  agent: string;
  period: string | null;
  sample_size: number | null;
  dataset_version: string | null;
  formula: string | null;
  note: string | null;
}

export interface TraceStep {
  node: string;
  started_at: string;
  status: "done" | "skipped" | "unsupported" | "timed_out" | "failed" | string;
  duration_ms: number;
  error?: string;
}

export interface Analysis {
  status: "answered" | "insufficient_data" | "unsupported" | string;
  answer: string[];
  criteria: string[];
  findings: { agent: string; headline: string | null; details: string[]; evidence: string[] }[];
  evidence: Evidence[];
  evidence_kinds: Record<EvidenceKind, string>;
  limitations: string[];
  conflicts: string[];
  run_id: string;
  question: string;
  plan: string[];
  removed_unsupported_sentences: { agent: string; sentence: string; ungrounded_numbers: number[] }[];
  how_it_was_reached: TraceStep[];
  llm: { provider: string; model: string; calls: number; input_tokens: number; output_tokens: number; cost_usd: number };
  disclaimer: string;
}

export class AnalystError extends Error {
  constructor(
    message: string,
    readonly kind: "unreachable" | "rejected" | "failed",
  ) {
    super(message);
  }
}

export async function ask(question: string, signal?: AbortSignal): Promise<Analysis> {
  let res: Response;
  try {
    res = await fetch(`${API}/api/v1/ai/chat`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ question }),
      signal,
    });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new AnalystError("The PropIntel API is not reachable, so the analyst cannot run.", "unreachable");
  }
  if (res.status === 422) throw new AnalystError("Questions need 3 to 1,000 characters.", "rejected");
  if (res.status === 429) throw new AnalystError("Too many questions in a short time. Wait a moment and try again.", "rejected");
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    throw new AnalystError(body?.error?.message ?? `The analyst failed (HTTP ${res.status}).`, "failed");
  }
  return res.json();
}

export async function loadAnalysis(runId: string): Promise<Analysis | null> {
  try {
    const res = await fetch(`${API}/api/v1/ai/analyses/${encodeURIComponent(runId)}`);
    return res.ok ? res.json() : null;
  } catch {
    return null;
  }
}

export async function provider(): Promise<string | null> {
  try {
    const res = await fetch(`${API}/api/v1/health`);
    if (!res.ok) return null;
    return (await res.json()).llm_provider ?? null;
  } catch {
    return null;
  }
}

const dec2 = new Intl.NumberFormat("en-AE", { maximumFractionDigits: 2 });

export function formatValue(e: Pick<Evidence, "value" | "unit">): string {
  if (e.value == null) return "—";
  switch (e.unit) {
    case "AED":
      return `AED ${aed.format(e.value)}`;
    case "AED/month":
      return `AED ${aed.format(e.value)} / month`;
    case "AED/sqft":
      return `AED ${aed.format(e.value)} / sq ft`;
    case "%":
      return `${dec2.format(e.value)}%`;
    case "sqft":
    case "sq ft":
      return `${aed.format(e.value)} sq ft`;
    case "index":
      return dec2.format(e.value);
    case "count":
    case "sales":
      return aed.format(e.value);
    default:
      return `${dec2.format(e.value)} ${e.unit}`;
  }
}

export const STEP_LABEL: Record<string, string> = {
  understand: "Understand the question",
  plan: "Plan the specialists",
  research: "Property research",
  valuation: "Valuation",
  rental: "Rental analysis",
  market: "Market intelligence",
  validate: "Check every number",
  resolve: "Resolve conflicts",
  strategist: "Strategist",
  report: "Write the report",
  store: "Save the run",
};

export const EXAMPLES = [
  "Is a 2 bedroom apartment in Dubai Marina for 1.8 million AED a good investment if rent is 120,000 a year?",
  "How has UAE inflation changed over the last 10 years?",
  "What yield would I get on a JVC studio bought for 650k renting at 4,500 per month?",
  "Compare price trends in Business Bay and Downtown Dubai over the last 3 years.",
];
