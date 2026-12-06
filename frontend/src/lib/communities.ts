/* Community statistics for the landing hero.

   Real data comes from GET /api/v1/market/communities (DLD market sales). Until the DLD files are
   imported that endpoint answers "unavailable", and the hero shows this DEMO dataset instead:
   real community names with made-up figures. Every demo figure is shown with a "Demo data" label,
   and the page carries a Demo data ribbon, so a demo value can never pass for a record. */

export type Metric = "ppsf" | "volume";

export interface Community {
  name: string;
  medianPpsf: number | null; // AED per sq ft
  medianPrice: number | null; // AED
  sales: number;
  period: string;
}

export interface CommunityData {
  isDemo: boolean;
  source: string;
  period: string;
  version: string | null;
  communities: Community[];
}

const DEMO_PERIOD = "Demo period";

// Made-up values for layout and interaction only. Not records.
const DEMO: [string, number, number][] = [
  ["Dubai Marina", 1890, 6120],
  ["Jumeirah Village Circle", 1120, 9840],
  ["Business Bay", 2210, 7310],
  ["Downtown Dubai", 2980, 4260],
  ["Palm Jumeirah", 3420, 2890],
  ["Dubai Hills Estate", 2140, 5170],
  ["Jumeirah Lake Towers", 1460, 4380],
  ["Arabian Ranches", 1310, 1720],
  ["Dubai Silicon Oasis", 890, 3310],
  ["International City", 640, 2950],
  ["Al Furjan", 1240, 2640],
  ["Town Square", 1010, 2470],
  ["Motor City", 1180, 1380],
  ["Dubai Sports City", 960, 2210],
  ["Mirdif", 1020, 940],
  ["Al Barsha", 1350, 1610],
  ["Dubai Creek Harbour", 2060, 3880],
  ["Meydan", 1640, 3050],
  ["Damac Hills", 1270, 2730],
  ["Arjan", 1090, 2580],
  ["Jumeirah Beach Residence", 2350, 1460],
  ["The Springs", 1480, 820],
  ["Discovery Gardens", 820, 1230],
  ["Mohammed Bin Rashid City", 2260, 3420],
];

export const DEMO_DATA: CommunityData = {
  isDemo: true,
  source: "Demo data, not DLD records",
  period: DEMO_PERIOD,
  version: null,
  communities: DEMO.map(([name, ppsf, sales]) => ({
    name,
    medianPpsf: ppsf,
    medianPrice: Math.round((ppsf * 1150) / 1000) * 1000,
    sales,
    period: DEMO_PERIOD,
  })),
};

import { API } from "@/lib/api";

interface ApiCommunity {
  community: string;
  sales: number;
  median_price_aed: number | null;
  median_price_per_sqft: number | null;
  period: { start: string; end: string };
}

/** Real community statistics when DLD data is imported; the demo set otherwise (or if the API is down). */
export async function loadCommunities(signal?: AbortSignal): Promise<CommunityData> {
  try {
    const res = await fetch(`${API}/api/v1/market/communities?months=12&limit=40`, { signal });
    if (!res.ok) return DEMO_DATA;
    const body = await res.json();
    if (body.status !== "ok" || !body.communities?.length) return DEMO_DATA;
    const period = `${body.period.start} to ${body.period.end}`;
    return {
      isDemo: false,
      source: body.source,
      period,
      version: body.dataset_version,
      communities: (body.communities as ApiCommunity[]).map((c) => ({
        name: c.community,
        medianPpsf: c.median_price_per_sqft,
        medianPrice: c.median_price_aed,
        sales: c.sales,
        period: `${c.period.start} to ${c.period.end}`,
      })),
    };
  } catch {
    return DEMO_DATA;
  }
}

export const aed = new Intl.NumberFormat("en-AE", { maximumFractionDigits: 0 });

export function metricValue(c: Community, metric: Metric): number | null {
  return metric === "ppsf" ? c.medianPpsf : c.sales;
}

export function metricText(c: Community, metric: Metric): string {
  const v = metricValue(c, metric);
  if (v == null) return "Too few sales to show";
  return metric === "ppsf" ? `AED ${aed.format(v)} per sq ft` : `${aed.format(v)} sales`;
}

export const METRIC_LABEL: Record<Metric, string> = {
  ppsf: "Median price per sq ft",
  volume: "Number of sales",
};

