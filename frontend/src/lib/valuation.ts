/* Valuation model API (backend/app/services/valuation.py) and the report endpoint. */

import { API } from "@/lib/api";
import { DEMO_DATA } from "@/lib/communities";
import type { Figure } from "@/lib/market";

export interface ValuationRequest {
  community: string;
  property_type: "Unit" | "Villa";
  bedrooms: number | null;
  size_sqft: number;
  registration_type?: "off_plan" | "ready" | null;
  has_parking?: boolean | null;
}

export interface Valuation {
  estimated_value: Figure;
  estimated_price_per_sqft: Figure;
  interval: { level: number; value_low_aed: number; value_high_aed: number; measured_holdout_coverage: number } | null;
  interval_note: string | null;
  model_version: string;
  is_demo_model: boolean;
  reliability: "high" | "medium" | "low";
  comparable_sales: number;
  main_factors: { factor: string; effect_pct: number; direction: "raises" | "lowers" }[];
  as_of: string;
  disclaimer: string;
  demo?: boolean;
}

export type ValuationOutcome =
  | { status: "ok"; data: Valuation }
  | { status: "no_model" | "too_few" | "invalid" | "unreachable"; message: string };

export async function predict(req: ValuationRequest): Promise<ValuationOutcome> {
  try {
    const res = await fetch(`${API}/api/v1/valuation/predict`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(req),
    });
    const body = await res.json().catch(() => null);
    if (res.ok) return { status: "ok", data: body };
    const message = body?.error?.message ?? body?.detail?.[0]?.msg ?? `HTTP ${res.status}`;
    if (res.status === 503) return { status: "no_model", message };
    if (body?.error?.code === "insufficient_data") return { status: "too_few", message };
    return { status: "invalid", message };
  } catch {
    return { status: "unreachable", message: "The PropIntel API is not reachable." };
  }
}

/** Demo data only: a made-up estimate from the demo community figures, labelled everywhere. */
export function demoValuation(req: ValuationRequest): Valuation {
  const c = DEMO_DATA.communities.find((x) => x.name.toLowerCase() === req.community.toLowerCase());
  const ppsf = (c?.medianPpsf ?? 1_400) * (req.property_type === "Villa" ? 1.08 : 1) * (1 + ((req.bedrooms ?? 1) - 1) * -0.02);
  const value = Math.round((ppsf * req.size_sqft) / 1000) * 1000;
  const prov = { source: "Demo data, not a trained model", dataset_version: "demo", period_start: null, period_end: null, sample_size: 120, is_demo: true };
  return {
    demo: true,
    estimated_value: { label: "Estimated value", value, unit: "AED", kind: "estimate", provenance: prov },
    estimated_price_per_sqft: { label: "Estimated price per sq ft", value: Math.round(ppsf), unit: "AED/sqft", kind: "estimate", provenance: prov },
    interval: { level: 0.8, value_low_aed: Math.round((value * 0.88) / 1000) * 1000, value_high_aed: Math.round((value * 1.12) / 1000) * 1000, measured_holdout_coverage: 0.81 },
    interval_note: null,
    model_version: "demo",
    is_demo_model: true,
    reliability: "medium",
    comparable_sales: 120,
    main_factors: [
      { factor: "Community price level (prior months)", effect_pct: 14.2, direction: "raises" },
      { factor: "Size", effect_pct: -6.1, direction: "lowers" },
      { factor: "Bedrooms", effect_pct: 3.4, direction: "raises" },
    ],
    as_of: "2026-11-01",
    disclaimer: "Demo data: made-up figures, not a model estimate.",
  };
}

/** Design plan 3: the price against the estimated range, with shape and label, never colour alone. */
export function priceSignal(price: number, v: Valuation) {
  if (!v.interval) return null;
  const { value_low_aed: low, value_high_aed: high, level } = v.interval;
  const range = `the estimated range AED ${Math.round(low).toLocaleString("en-AE")} to ${Math.round(high).toLocaleString("en-AE")} (${Math.round(level * 100)}% interval, ${v.comparable_sales} comparable sales)`;
  const p = `AED ${Math.round(price).toLocaleString("en-AE")}`;
  if (price < low) return { tone: "ok" as const, label: "Potentially undervalued", text: `${p} is below ${range}.` };
  if (price > high) return { tone: "risk" as const, label: "Potentially overpriced", text: `${p} is above ${range}.` };
  return { tone: "warn" as const, label: "Fairly priced", text: `${p} is within ${range}.` };
}

export interface ReportRequest {
  property: { community?: string | null; property_type?: "Unit" | "Villa" | null; bedrooms?: number | null; size_sqft?: number | null; title?: string | null };
  investment: Record<string, unknown>;
  analysis_run_id?: string | null;
}

export async function generateReport(req: ReportRequest): Promise<{ ok: true; blob: Blob; filename: string } | { ok: false; message: string }> {
  try {
    const res = await fetch(`${API}/api/v1/reports/generate`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(req),
    });
    if (!res.ok) {
      const body = await res.json().catch(() => null);
      return { ok: false, message: body?.error?.message ?? body?.detail?.[0]?.msg ?? `The report failed (HTTP ${res.status}).` };
    }
    const name = /filename="([^"]+)"/.exec(res.headers.get("content-disposition") ?? "")?.[1] ?? "propintel-report.pdf";
    return { ok: true, blob: await res.blob(), filename: name };
  } catch {
    return { ok: false, message: "The PropIntel API is not reachable, so the report cannot be generated." };
  }
}
