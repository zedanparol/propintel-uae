/* Market and economics API (backend/app/services/market.py, economics.py). Each call resolves to
   { status: "ok" | "unavailable" | "unreachable", ... } so pages can say exactly why a figure is
   missing instead of showing an empty chart. */

import { API } from "@/lib/api";

export type Kind = "record" | "estimate" | "calculated" | "assumption" | "interpretation";

export interface Provenance {
  source: string | null;
  dataset_version: string | null;
  period_start: string | null;
  period_end: string | null;
  sample_size: number | null;
  is_demo?: boolean;
}

export interface Figure {
  label: string;
  value: number | null;
  unit: string;
  kind: Kind;
  formula?: string | null;
  provenance?: Provenance | null;
  note?: string | null;
}

export type Unavailable = { status: "unavailable"; message: string } | { status: "unreachable"; message: string };

export interface Overview {
  status: "ok";
  period: { start: string | null; end: string | null; months: number | null };
  figures: Figure[];
  rents_status: "ok" | "unavailable";
  demo?: boolean;
}

export interface CommunityRow {
  community: string;
  sales: number;
  median_price_aed: number | null;
  median_price_per_sqft: number | null;
  period: { start: string; end: string };
  note: string | null;
  gross_yield_pct: number | null;
  yield_segments: number;
  rent_contracts: number | null;
}

export interface Communities {
  status: "ok";
  source: string;
  dataset_version: string;
  period: { start: string | null; end: string | null; months: number | null };
  min_sample_size: number;
  rents_status: "ok" | "unavailable";
  yield: { kind: "calculated"; formula: string };
  communities: CommunityRow[];
  demo?: boolean;
}

export interface TrendPoint {
  period: string;
  sales: number;
  median_price_per_sqft: number | null;
  note: string | null;
}

export interface Trends {
  status: "ok";
  source: string;
  dataset_version: string;
  frequency: "quarter" | "month";
  min_sample_size: number;
  points: TrendPoint[];
  demo?: boolean;
}

export interface CpiSeries {
  key: string;
  label: string;
  frequency: string;
  base: string | null;
  unit: string;
  kind: Kind;
  source: string;
  licence: string;
  dataset_version: string;
  points: { period: string; value: number }[];
}

export interface Cpi {
  status: "ok";
  series: CpiSeries[];
}

export interface CpiAdjustment {
  nominal_aed: number;
  real_aed: number;
  kind: "calculated";
  formula: string;
  cpi_period: number;
  cpi_reference: number;
  base: string;
  note: string;
}

async function get<T extends { status: string }>(path: string): Promise<T | Unavailable> {
  try {
    const res = await fetch(`${API}/api/v1${path}`);
    const body = await res.json().catch(() => null);
    if (!res.ok) return { status: "unavailable", message: body?.error?.message ?? `HTTP ${res.status}` };
    if (body?.status === "unavailable") return { status: "unavailable", message: body.message };
    return body as T;
  } catch {
    return { status: "unreachable", message: "The PropIntel API is not reachable." };
  }
}

export const getOverview = (months: number) => get<Overview>(`/market/overview?months=${months}`);
export const getCommunities = (months: number, limit = 200) => get<Communities>(`/market/communities?months=${months}&limit=${limit}`);
export const getTrends = (freq: "Q" | "M", community?: string, propertyType?: string) => {
  const q = new URLSearchParams({ freq });
  if (community) q.set("community", community);
  if (propertyType) q.set("property_type", propertyType);
  return get<Trends>(`/market/trends?${q}`);
};
export const getCpi = () => get<Cpi>("/economics/cpi");

export async function adjustForCpi(amount: number, period: string, reference: string): Promise<CpiAdjustment | Unavailable> {
  try {
    const q = new URLSearchParams({ amount_aed: String(amount), period, reference });
    const res = await fetch(`${API}/api/v1/economics/cpi/adjust?${q}`);
    const body = await res.json().catch(() => null);
    if (!res.ok) return { status: "unavailable", message: body?.error?.message ?? `HTTP ${res.status}` };
    return body;
  } catch {
    return { status: "unreachable", message: "The PropIntel API is not reachable." };
  }
}

/* ---------- formatting ---------- */

const whole = new Intl.NumberFormat("en-AE", { maximumFractionDigits: 0 });
const two = new Intl.NumberFormat("en-AE", { maximumFractionDigits: 2 });

export function formatFigure(value: number | null, unit: string): string {
  if (value == null) return "Not shown";
  switch (unit) {
    case "AED":
      return `AED ${whole.format(value)}`;
    case "AED/sqft":
      return `AED ${whole.format(value)} / sq ft`;
    case "%":
      return `${two.format(value)}%`;
    case "count":
      return whole.format(value);
    case "index":
      return two.format(value);
    default:
      return `${two.format(value)} ${unit}`;
  }
}

export const aedCompact = (v: number) =>
  v >= 1_000_000 ? `AED ${two.format(v / 1_000_000)}M` : v >= 1_000 ? `AED ${whole.format(v / 1_000)}k` : `AED ${whole.format(v)}`;
