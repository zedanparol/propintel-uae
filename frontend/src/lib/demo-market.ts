/* Demo data for previewing the market pages before DLD records are imported. Made-up,
   deterministic figures for real community names. Every response carries demo: true and the
   pages label every figure "Demo data". Never mixed with real records. */

import { DEMO_DATA } from "@/lib/communities";
import type { Communities, Overview, Trends } from "@/lib/market";

const PERIOD = { start: "2025-12-01", end: "2026-11-30", months: 12 };
const DEMO_SOURCE = "Demo data, not DLD records";

function seeded(text: string) {
  let h = 2166136261;
  for (const c of text) h = Math.imul(h ^ c.charCodeAt(0), 16777619);
  return () => ((h = Math.imul(h ^ (h >>> 15), 2246822507) ^ Math.imul(h ^ (h >>> 13), 3266489909)) >>> 0) / 4294967296;
}

export function demoCommunities(): Communities {
  return {
    status: "ok",
    demo: true,
    source: DEMO_SOURCE,
    dataset_version: "demo",
    period: PERIOD,
    min_sample_size: 30,
    rents_status: "ok",
    yield: { kind: "calculated", formula: "Demo data: made-up yields" },
    communities: DEMO_DATA.communities
      .map((c) => {
        const rnd = seeded(c.name);
        return {
          community: c.name,
          sales: c.sales,
          median_price_aed: c.medianPrice,
          median_price_per_sqft: c.medianPpsf,
          period: { start: PERIOD.start, end: PERIOD.end },
          note: null,
          gross_yield_pct: Math.round((4.6 + rnd() * 3.4 - (c.medianPpsf ?? 1500) / 2000) * 100) / 100,
          yield_segments: 2 + Math.floor(rnd() * 9),
          rent_contracts: Math.round(c.sales * (1.4 + rnd())),
        };
      })
      .sort((a, b) => b.sales - a.sales),
  };
}

export function demoOverview(): Overview {
  const rows = DEMO_DATA.communities;
  const sales = rows.reduce((s, c) => s + c.sales, 0);
  const contracts = Math.round(sales * 1.8);
  const prov = { source: DEMO_SOURCE, dataset_version: "demo", period_start: PERIOD.start, period_end: PERIOD.end, sample_size: sales, is_demo: true };
  const rentProv = { ...prov, sample_size: contracts };
  return {
    status: "ok",
    demo: true,
    period: PERIOD,
    rents_status: "ok",
    figures: [
      { label: "Recorded market sales", value: sales, unit: "count", kind: "record", provenance: prov },
      { label: "Total value of market sales", value: rows.reduce((s, c) => s + c.sales * (c.medianPrice ?? 0), 0), unit: "AED", kind: "record", provenance: prov },
      { label: "Median sale price", value: 1_610_000, unit: "AED", kind: "record", provenance: prov },
      { label: "Median price per sq ft", value: 1_420, unit: "AED/sqft", kind: "record", provenance: prov },
      { label: "Registered rental contracts (single units)", value: contracts, unit: "count", kind: "record", provenance: rentProv },
      { label: "Median annual rent", value: 96_000, unit: "AED", kind: "record", provenance: rentProv },
      {
        label: "Gross rental yield (typical segment)",
        value: 6.4,
        unit: "%",
        kind: "calculated",
        formula: "median annual rent / median sale price x 100, per segment; median across segments",
        provenance: { ...prov, sample_size: sales + contracts },
      },
    ],
  };
}

export function demoTrends(community?: string): Trends {
  const name = community || "Dubai";
  const rnd = seeded(name);
  const base = DEMO_DATA.communities.find((c) => c.name === community)?.medianPpsf ?? 1_400;
  const quarters: string[] = [];
  for (let y = 2021; y <= 2026; y++) for (let q = 1; q <= 4; q++) if (!(y === 2026 && q > 3)) quarters.push(`${y}Q${q}`);
  let level = base * (0.62 + rnd() * 0.1);
  const growth = (base / level) ** (1 / (quarters.length - 1));
  return {
    status: "ok",
    demo: true,
    source: DEMO_SOURCE,
    dataset_version: "demo",
    frequency: "quarter",
    min_sample_size: 30,
    points: quarters.map((p, i) => {
      if (i > 0) level *= growth * (0.985 + rnd() * 0.03);
      const sales = Math.round((community ? 160 : 9_000) * (0.7 + i / quarters.length + rnd() * 0.25));
      return { period: p, sales, median_price_per_sqft: Math.round(level), note: null };
    }),
  };
}
