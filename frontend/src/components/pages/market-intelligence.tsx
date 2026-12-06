"use client";

/* Market Intelligence: median price per sq ft and sales volume by quarter, for all of Dubai and
   up to three communities, and prices against UAE inflation, both indexed to 100 at a common base
   year on one axis (design plan 12, item 16: never two y-axes). */

import { useEffect, useMemo, useState } from "react";

import { SERIES } from "@/components/charts/chart-utils";
import LineChart, { type LineSeries } from "@/components/charts/line-chart";
import { DemoBanner, DemoChip, KindMarker, Loading, PageHeader, Panel, Unavailable, useDemo } from "@/components/shell/ui";
import { demoCommunities, demoTrends } from "@/lib/demo-market";
import { type Communities, type Cpi, type Trends, type Unavailable as U, getCommunities, getCpi, getTrends } from "@/lib/market";

const MAX = 3;
const whole = new Intl.NumberFormat("en-AE", { maximumFractionDigits: 0 });
const one = new Intl.NumberFormat("en-AE", { maximumFractionDigits: 1 });

/** Yearly average of quarterly medians (calculated), only for years with all four quarters. */
function yearly(points: Trends["points"]) {
  const by = new Map<string, number[]>();
  for (const p of points) {
    if (p.median_price_per_sqft == null) continue;
    const y = p.period.slice(0, 4);
    by.set(y, [...(by.get(y) ?? []), p.median_price_per_sqft]);
  }
  return new Map([...by].filter(([, v]) => v.length === 4).map(([y, v]) => [y, v.reduce((a, b) => a + b, 0) / v.length]));
}

export default function MarketIntelligence() {
  const [demo, setDemo] = useDemo();
  const [communities, setCommunities] = useState<Communities | U | null>(null);
  const [picked, setPicked] = useState<string[]>([]);
  // Colour follows the community, not its position: each pick keeps its slot until removed.
  const [slots, setSlots] = useState<Record<string, number>>({});
  const add = (name: string) => {
    const used = new Set(picked.map((p) => slots[p]));
    const slot = [1, 2, 3].find((n) => !used.has(n)) ?? 1;
    setSlots((s) => ({ ...s, [name]: slot }));
    setPicked((x) => [...x, name]);
  };
  const colourOf = (k: string) => SERIES[k ? (slots[k] ?? 1) : 0];
  const [trends, setTrends] = useState<Record<string, Trends | U>>({});
  const [cpi, setCpi] = useState<Cpi | U | null>(null);

  useEffect(() => {
    getCpi().then(setCpi);
  }, []);

  useEffect(() => {
    let live = true;
    // eslint-disable-next-line react-hooks/set-state-in-effect -- reset when switching between real and demo data
    setTrends({});
    if (demo) {
      setCommunities(demoCommunities());
      setSlots({ "Dubai Marina": 1, "Jumeirah Village Circle": 2 });
      setPicked(["Dubai Marina", "Jumeirah Village Circle"]);
      return;
    }
    setCommunities(null);
    setPicked([]);
    getCommunities(0, 200).then((c) => live && setCommunities(c));
    return () => {
      live = false;
    };
  }, [demo]);

  useEffect(() => {
    if (!communities || communities.status !== "ok") return;
    const want = ["", ...picked].filter((k) => !(k in trends));
    if (!want.length) return;
    let live = true;
    Promise.all(want.map((k) => (demo ? Promise.resolve(demoTrends(k || undefined)) : getTrends("Q", k || undefined)))).then((res) => {
      if (!live) return;
      setTrends((t) => ({ ...t, ...Object.fromEntries(want.map((k, i) => [k, res[i]])) }));
    });
    return () => {
      live = false;
    };
  }, [communities, picked, trends, demo]);

  const keys = ["", ...picked];
  const ready = keys.filter((k) => trends[k]?.status === "ok").map((k) => [k, trends[k] as Trends] as const);
  const label = (k: string) => k || "All Dubai";

  const priceSeries: LineSeries[] = ready.map(([k, t]) => ({
    key: k || "all",
    label: label(k),
    color: colourOf(k),
    points: t.points.map((p) => ({ x: p.period, y: p.median_price_per_sqft })),
  }));
  const salesSeries: LineSeries[] = ready.map(([k, t]) => ({
    key: k || "all",
    label: label(k),
    color: colourOf(k),
    points: t.points.map((p) => ({ x: p.period, y: p.sales })),
  }));

  const indexed = useMemo(() => {
    const all = trends[""];
    const uae = cpi?.status === "ok" ? cpi.series.find((s) => s.key === "world_bank_fp_cpi_totl") : null;
    if (!all || all.status !== "ok" || !uae) return null;
    const prices = yearly(all.points);
    const cpiBy = new Map(uae.points.map((p) => [p.period, p.value]));
    const years = [...prices.keys()].filter((y) => cpiBy.has(y)).sort();
    if (years.length < 2) return { years, series: [] as LineSeries[] };
    const base = years[0];
    return {
      years,
      base,
      series: [
        { key: "price", label: "Median price per sq ft, all Dubai", color: SERIES[0], points: years.map((y) => ({ x: y, y: (prices.get(y)! / prices.get(base)!) * 100 })) },
        { key: "cpi", label: "UAE consumer prices (CPI)", color: SERIES[3], points: years.map((y) => ({ x: y, y: (cpiBy.get(y)! / cpiBy.get(base)!) * 100 })) },
      ] as LineSeries[],
    };
  }, [trends, cpi]);

  const options = communities?.status === "ok" ? communities.communities.map((c) => c.community).filter((c) => !picked.includes(c)) : [];
  const isDemo = demo && communities?.status === "ok";

  return (
    <main className="mx-auto flex w-full max-w-[1240px] flex-col gap-6 px-[clamp(16px,3vw,40px)] py-8">
      <PageHeader
        title="Market Intelligence"
        description="How prices and sales activity moved, community by community, and how prices compare with general inflation."
        right={isDemo ? <DemoChip /> : undefined}
      />
      {demo && <DemoBanner onExit={() => setDemo(false)} />}
      {!communities ? (
        <Loading label="Loading communities" />
      ) : communities.status !== "ok" ? (
        <Unavailable
          status={communities.status}
          message={communities.message}
          what="Price trends need the DLD sales file"
          onDemo={communities.status === "unavailable" ? () => setDemo(true) : undefined}
        />
      ) : (
        <>
          <Panel>
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[13px] text-ink-2">Compare with all Dubai:</span>
              {picked.map((p) => (
                <span key={p} className="inline-flex items-center gap-1 rounded-full bg-accent-soft py-1 pl-3 pr-1 text-[13px] text-accent">
                  {p}
                  <button type="button" aria-label={`Remove ${p}`} onClick={() => setPicked((x) => x.filter((y) => y !== p))} className="h-6 w-6 rounded-full hover:bg-surface">
                    ×
                  </button>
                </span>
              ))}
              {picked.length < MAX && (
                <label>
                  <span className="sr-only">Add a community</span>
                  <select
                    value=""
                    onChange={(e) => e.target.value && add(e.target.value)}
                    className="h-9 rounded-full border border-line bg-surface px-3 text-[13px] text-ink"
                  >
                    <option value="">Add a community…</option>
                    {options.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              <span className="ml-auto">
                <KindMarker kind="record" />
              </span>
            </div>
          </Panel>

          <Panel>
            {priceSeries.length ? (
              <LineChart
                title="Median price per sq ft, by quarter (AED)"
                series={priceSeries}
                format={(v) => `AED ${whole.format(v)}`}
                caption={`Median of recorded market sales in each quarter. Quarters with fewer than ${communities.min_sample_size} sales show a gap. ${isDemo ? "Demo data." : `Source: ${communities.source}.`}`}
              />
            ) : (
              <Loading label="Loading trends" />
            )}
          </Panel>

          <div className="grid gap-6 lg:grid-cols-2">
            <Panel>
              {salesSeries.length ? (
                <LineChart
                  title="Market sales per quarter"
                  series={salesSeries.length > 1 ? salesSeries.slice(1) : salesSeries}
                  format={(v) => whole.format(v)}
                  zeroBased
                  height={240}
                  caption={salesSeries.length > 1 ? "Selected communities only: all Dubai is on the Overview page, on its own scale." : "Count of recorded market sales."}
                />
              ) : (
                <Loading label="Loading trends" />
              )}
            </Panel>
            <Panel>
              {cpi?.status !== "ok" ? (
                <p className="text-[14px] text-ink-2">{cpi ? cpi.message : "Loading inflation…"}</p>
              ) : !indexed || indexed.series.length === 0 ? (
                <p className="text-[14px] text-ink-2">Not enough complete years of price data to compare with inflation yet.</p>
              ) : (
                <LineChart
                  title={`Prices against inflation (${indexed.base} = 100)`}
                  series={indexed.series}
                  format={(v) => one.format(v)}
                  baseline={100}
                  height={240}
                  caption={`Both indexed to 100 in ${indexed.base}. Prices: yearly average of quarterly medians (calculated${isDemo ? ", Demo data" : ""}). CPI: World Bank (CC BY 4.0), a purchasing-power comparison, not a property price index.`}
                />
              )}
            </Panel>
          </div>
        </>
      )}
    </main>
  );
}
