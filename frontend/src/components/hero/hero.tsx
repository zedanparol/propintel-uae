"use client";

/* Landing hero ("Real city", chosen from three prototypes on 2026-12-06). The actual Downtown
   Dubai skyline, slowly orbiting, with the copy on a pearl wash to the left and a ranked
   community card to the right. Community figures stay in the card: no community positions are
   invented on the map. */

import dynamic from "next/dynamic";
import Link from "next/link";
import { useCallback, useMemo, useState } from "react";

import type { CommunityData, Metric } from "@/lib/communities";
import { metricText, metricValue } from "@/lib/communities";
import { kindLabel } from "@/lib/map-data";

import type { PickedBuilding } from "./city-map";
import { DemoRibbon, HeroCopy, Inspector, MetricControl, prefersReducedMotion } from "./parts";

const MapView = dynamic(() => import("./city-map"), { ssr: false, loading: () => <div className="h-full w-full bg-muted" /> });

const BASIS: Record<string, string> = {
  p: "published height (Overture)",
  e: "floors × 3.2 m (estimate)",
  g: "GHSL height grid (estimate)",
  u: "unknown, drawn at 6 m",
};

export default function Hero({ data }: { data: CommunityData }) {
  const [metric, setMetric] = useState<Metric>("ppsf");
  const [building, setBuilding] = useState<PickedBuilding | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [focused, setFocused] = useState<string | null>(null);
  const reduced = useMemo(() => prefersReducedMotion(), []);
  const onPick = useCallback((b: PickedBuilding | null) => setBuilding(b), []);
  const onStatus = useCallback((s: string | null) => setStatus(s), []);
  const ranked = useMemo(
    () => [...data.communities].sort((a, b) => (metricValue(b, metric) ?? -1) - (metricValue(a, metric) ?? -1)).slice(0, 8),
    [data, metric],
  );
  const max = metricValue(ranked[0], metric) ?? 1;
  const community = data.communities.find((c) => c.name === focused) ?? null;

  const buildingCard = building && (
          <aside aria-live="polite" className="glass glass-solid w-[min(300px,calc(100vw-32px))] p-4 text-[13px]">
            <div className="flex items-start justify-between">
              <h2 className="wdth-condensed text-[16px] font-[600]">{building.props.n || building.props.na || kindLabel(building.props)}</h2>
              <button aria-label="Close" onClick={() => setBuilding(null)} className="-mr-1 -mt-1 h-8 w-8 rounded-full text-ink-3 hover:bg-muted">
                ×
              </button>
            </div>
            <dl className="figures mt-2 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
              <dt className="text-ink-3">Height</dt>
              <dd className="text-right">{Math.round(building.height)} m</dd>
              <dt className="text-ink-3">Basis</dt>
              <dd className="text-right">{BASIS[building.basis] ?? building.basis}</dd>
            </dl>
            <p className="mt-2 text-[12px] text-ink-3">
              {building.records
                ? "This building has linked DLD records."
                : "No linked DLD records yet. Sales and rents appear here once records are imported and linked."}
            </p>
            <Link
              href={`/explore/map?select=${encodeURIComponent(building.id)}&at=${building.lon.toFixed(6)},${building.lat.toFixed(6)}&h=${Math.round(building.height)}`}
              className="mt-3 inline-flex h-9 items-center rounded-full bg-accent px-4 text-[13px] font-[560] text-white transition-transform duration-150 ease-[var(--ease-out)] active:scale-[0.97]"
            >
              Open on the property map
            </Link>
          </aside>
        );

  return (
    // Desktop: the map fills the hero behind the copy. Mobile (design plan 6): copy first, then
    // the map as its own block, with the credit and the building card inside the map block.
    <section aria-label="Introduction" className="relative flex flex-col overflow-hidden md:block md:h-[100svh] md:min-h-[640px]">
      <div className="relative order-2 h-[56svh] min-h-[360px] md:absolute md:inset-0 md:h-auto">
        <MapView onPick={onPick} reduced={reduced} onStatus={onStatus} />
        <div className="absolute bottom-10 right-3 z-20 flex flex-col items-end gap-2 md:bottom-20 md:right-[clamp(16px,3vw,40px)]">
          {buildingCard}
          <p className="glass px-3 py-1.5 text-[11px] text-ink-3">
            {status ?? "Downtown Dubai · buildings © Overture Maps (ODbL) · heights partly estimated"}
          </p>
        </div>
      </div>
      <div className="pointer-events-none absolute inset-y-0 left-0 hidden w-[62%] bg-[linear-gradient(to_right,var(--bg)_0%,color-mix(in_oklab,var(--bg)_88%,transparent)_45%,transparent_100%)] md:block" />
      <div className="pointer-events-none relative z-10 flex flex-col px-[clamp(20px,5vw,72px)] pb-8 pt-24 md:h-full md:justify-center md:pb-0 md:pt-0">
        <div className="pointer-events-auto mb-6 w-fit">
          <DemoRibbon data={data} />
        </div>
        <div className="pointer-events-auto w-fit max-w-[34rem]">
          <HeroCopy />
        </div>
      </div>

      <div className="absolute right-[clamp(16px,3vw,40px)] top-24 z-20 flex w-[min(340px,calc(100vw-32px))] flex-col gap-3 max-md:hidden">
        <MetricControl metric={metric} onChange={setMetric} data={data} />
        <div className="glass p-3">
          <p className="px-1 pb-2 text-[12px] text-ink-3">Top communities · {data.isDemo ? "Demo data" : data.period}</p>
          <ol className="figures flex flex-col gap-1">
            {ranked.map((c, i) => (
              <li key={c.name}>
                <button
                  onClick={() => setFocused(c.name)}
                  className="group grid w-full grid-cols-[18px_1fr_auto] items-center gap-2 rounded-lg px-1 py-1 text-left text-[13px] hover:bg-muted"
                >
                  <span className="text-ink-3">{i + 1}</span>
                  <span className="relative">
                    <span className="wdth-condensed relative z-10">{c.name}</span>
                    <span
                      aria-hidden
                      className="absolute inset-y-[-2px] left-[-4px] rounded bg-accent-soft"
                      style={{ width: `calc(${((metricValue(c, metric) ?? 0) / max) * 100}% + 4px)` }}
                    />
                  </span>
                  <span className="text-ink-2">{metricText(c, metric)}</span>
                </button>
              </li>
            ))}
          </ol>
        </div>
        {community && <Inspector community={community} data={data} onClose={() => setFocused(null)} />}
      </div>

    </section>
  );
}
