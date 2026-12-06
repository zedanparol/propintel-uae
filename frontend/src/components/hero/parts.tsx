"use client";

/* Landing hero pieces: headline, calls to action, the Demo data ribbon, the metric control,
   the table view and the community inspector. */

import { type Community, type CommunityData, METRIC_LABEL, type Metric, aed, metricText } from "@/lib/communities";

export function HeroCopy() {
  return (
    <div className="max-w-[34rem]">
      <h1 className="wdth-display text-[clamp(36px,5.2vw,68px)] font-[620] leading-[1.04] tracking-[-0.015em] text-ink">
        Judge Dubai property by registered deals, not asking prices.
      </h1>
      <p className="mt-5 max-w-[30rem] text-[18px] leading-[1.5] text-ink-2">
        Estimates of value, rent and yield built from Dubai Land Department records. Every figure shows its source,
        period and sample size.
      </p>
      <div className="mt-8 flex flex-wrap items-center gap-3">
        <a
          href="#market"
          className="inline-flex h-12 items-center rounded-full bg-accent px-6 text-[15px] font-[560] text-white shadow-[var(--shadow-1)] transition-transform duration-150 ease-[var(--ease-out)] active:scale-[0.97]"
        >
          Explore the market
        </a>
        <a
          href="#returns"
          className="inline-flex h-12 items-center rounded-full px-5 text-[15px] font-[520] text-accent underline-offset-4 hover:underline"
        >
          Run a yield calculation
        </a>
      </div>
      <p className="mt-6 text-[13px] text-ink-3">
        Informational only: not an official valuation, not financial advice.
      </p>
    </div>
  );
}

export function DemoRibbon({ data }: { data: CommunityData }) {
  if (!data.isDemo) return null;
  return (
    <div
      role="note"
      className="flex items-center gap-2 rounded-full border border-[color-mix(in_oklab,var(--sand)_55%,white)] bg-[color-mix(in_oklab,var(--sand)_18%,white)] px-3 py-1.5 text-[13px] text-sand-ink"
    >
      <span className="font-[620]">Demo data</span>
      <span>Sample figures, not DLD records. Real data replaces them once imported.</span>
    </div>
  );
}

export function MetricControl({ metric, onChange, data }: { metric: Metric; onChange: (m: Metric) => void; data: CommunityData }) {
  return (
    <div className="glass flex flex-col gap-2 p-3">
      <div role="radiogroup" aria-label="Rank communities by" className="flex gap-1 rounded-full bg-muted p-1">
        {(["ppsf", "volume"] as Metric[]).map((m) => (
          <button
            key={m}
            role="radio"
            aria-checked={metric === m}
            onClick={() => onChange(m)}
            className={`h-8 rounded-full px-3 text-[13px] transition-colors duration-150 ${
              metric === m ? "bg-surface font-[560] text-ink shadow-[var(--shadow-1)]" : "text-ink-2"
            }`}
          >
            {METRIC_LABEL[m]}
          </button>
        ))}
      </div>
      <p className="px-1 text-[12px] leading-snug text-ink-3">
        Ranked by {METRIC_LABEL[metric].toLowerCase()} · {data.period}
        {data.isDemo ? " · Demo data" : ` · ${data.source}`}
      </p>
    </div>
  );
}

export function Inspector({
  community,
  data,
  onClose,
}: {
  community: Community | null;
  data: CommunityData;
  onClose: () => void;
}) {
  if (!community) return null;
  return (
    <aside aria-live="polite" className="glass w-[min(320px,calc(100vw-32px))] p-4">
      <div className="flex items-start justify-between gap-3">
        <h2 className="wdth-condensed text-[18px] font-[600] leading-tight">{community.name}</h2>
        <button aria-label="Close" onClick={onClose} className="-mr-1 -mt-1 h-8 w-8 rounded-full text-ink-3 hover:bg-muted">
          ×
        </button>
      </div>
      <dl className="figures mt-3 grid grid-cols-2 gap-x-4 gap-y-2 text-[14px]">
        <dt className="text-ink-3">Median price per sq ft</dt>
        <dd className="text-right font-[560]">{metricText(community, "ppsf")}</dd>
        <dt className="text-ink-3">Median price</dt>
        <dd className="text-right font-[560]">{community.medianPrice ? `AED ${aed.format(community.medianPrice)}` : "—"}</dd>
        <dt className="text-ink-3">Sales (sample size)</dt>
        <dd className="text-right font-[560]">{aed.format(community.sales)}</dd>
      </dl>
      <p className="mt-3 text-[12px] leading-snug text-ink-3">
        {data.isDemo ? (
          <>
            <span className="font-[620] text-sand-ink">Demo data</span>: sample figures, not DLD records.
          </>
        ) : (
          <>
            {data.source}, {community.period}. Market sales only; flagged records excluded.
          </>
        )}
      </p>
    </aside>
  );
}

export function TableView({ data, metric, onPick }: { data: CommunityData; metric: Metric; onPick: (c: Community) => void }) {
  const rows = [...data.communities].sort((a, b) => (b.medianPpsf ?? 0) - (a.medianPpsf ?? 0));
  return (
    <div className="glass max-h-[40vh] overflow-auto p-2">
      <table className="figures w-full text-[14px]">
        <caption className="px-2 py-2 text-left text-[12px] text-ink-3">
          {data.isDemo ? "Demo data, not DLD records" : `${data.source}, ${data.period}`}
        </caption>
        <thead className="sticky top-0 bg-muted text-left text-[12px] text-ink-2">
          <tr>
            <th className="px-2 py-1.5 font-[520]">Community</th>
            <th className="px-2 py-1.5 text-right font-[520]">Median AED/sq ft</th>
            <th className="px-2 py-1.5 text-right font-[520]">Sales</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((c) => (
            <tr key={c.name} className="border-t border-line">
              <td className="px-2 py-1.5">
                <button className="wdth-condensed text-left hover:text-accent" onClick={() => onPick(c)}>
                  {c.name}
                </button>
              </td>
              <td className="px-2 py-1.5 text-right">{c.medianPpsf ? aed.format(c.medianPpsf) : "—"}</td>
              <td className={`px-2 py-1.5 text-right ${metric === "volume" ? "font-[560]" : ""}`}>{aed.format(c.sales)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function prefersReducedMotion(): boolean {
  return typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}
