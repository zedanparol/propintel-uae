"use client";

/* Overview: the figure ledger (design plan 6) - one aligned table of headline figures, each with
   its value, sample, kind and source - then sales per quarter and the most active communities. */

import { useEffect, useState } from "react";

import BarChart from "@/components/charts/bar-chart";
import LineChart from "@/components/charts/line-chart";
import { DemoBanner, DemoChip, KindMarker, Loading, PageHeader, Panel, Unavailable, useDemo } from "@/components/shell/ui";
import { demoCommunities, demoOverview, demoTrends } from "@/lib/demo-market";
import {
  type Communities,
  type Overview as OverviewData,
  type Trends,
  type Unavailable as U,
  formatFigure,
  getCommunities,
  getOverview,
  getTrends,
} from "@/lib/market";

const WINDOWS = [
  { months: 12, label: "Last 12 months" },
  { months: 36, label: "Last 3 years" },
  { months: 0, label: "All history" },
];
const whole = new Intl.NumberFormat("en-AE", { maximumFractionDigits: 0 });

export default function Overview() {
  const [demo, setDemo] = useDemo();
  const [months, setMonths] = useState(12);
  const [data, setData] = useState<{ overview: OverviewData | U; trends: Trends | U; communities: Communities | U } | null>(null);

  useEffect(() => {
    let live = true;
    if (demo) {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- demo data is synchronous
      setData({ overview: demoOverview(), trends: demoTrends(), communities: demoCommunities() });
      return;
    }
    setData(null);
    Promise.all([getOverview(months), getTrends("Q"), getCommunities(months, 10)]).then(([overview, trends, communities]) => {
      if (live) setData({ overview, trends, communities });
    });
    return () => {
      live = false;
    };
  }, [demo, months]);

  const o = data?.overview;
  return (
    <main className="mx-auto flex w-full max-w-[1240px] flex-col gap-6 px-[clamp(16px,3vw,40px)] py-8">
      <PageHeader
        title="Overview"
        description="Registered sales and rents in Dubai, from the imported Dubai Land Department datasets."
        right={
          <>
            {demo && <DemoChip />}
            <label className="text-[13px] text-ink-2">
              <span className="sr-only">Period</span>
              <select
                value={months}
                onChange={(e) => setMonths(Number(e.target.value))}
                disabled={demo}
                className="h-9 rounded-full border border-line bg-surface px-3 text-[13px] text-ink"
              >
                {WINDOWS.map((w) => (
                  <option key={w.months} value={w.months}>
                    {w.label}
                  </option>
                ))}
              </select>
            </label>
          </>
        }
      />
      {demo && <DemoBanner onExit={() => setDemo(false)} />}
      {!data || !o ? (
        <Loading label="Loading the figures" />
      ) : o.status !== "ok" ? (
        <Unavailable status={o.status} message={o.message} what="Market figures need the DLD sales and rents files" onDemo={o.status === "unavailable" ? () => setDemo(true) : undefined} />
      ) : (
        <>
          <Panel
            title="Figures"
            right={
              <p className="text-[12px] text-ink-3">
                {o.period.start} to {o.period.end}
                {o.rents_status !== "ok" && " · rents not imported"}
              </p>
            }
          >
            <div className="overflow-x-auto">
              <table className="figures w-full min-w-[640px] text-[14px]">
                <thead className="text-left text-[12px] text-ink-3">
                  <tr className="border-b border-line">
                    <th className="py-2 pr-4 font-[500]">Figure</th>
                    <th className="py-2 pr-4 text-right font-[500]">Value</th>
                    <th className="py-2 pr-4 text-right font-[500]">Sample</th>
                    <th className="py-2 pr-4 font-[500]">Kind</th>
                    <th className="py-2 font-[500]">Source</th>
                  </tr>
                </thead>
                <tbody>
                  {o.figures.map((f) => (
                    <tr key={f.label} className="border-b border-line align-top last:border-0">
                      <th scope="row" className="py-3 pr-4 text-left font-[500] text-ink">
                        {f.label}
                        {f.note && <p className="mt-1 max-w-[28rem] text-[12px] font-[400] leading-[1.45] text-ink-3">{f.note}</p>}
                        {f.formula && <p className="mt-1 max-w-[28rem] text-[12px] font-[400] leading-[1.45] text-ink-3">= {f.formula}</p>}
                      </th>
                      <td className="py-3 pr-4 text-right text-[16px] font-[620] text-ink">{formatFigure(f.value, f.unit)}</td>
                      <td className="py-3 pr-4 text-right text-ink-2">
                        {f.provenance?.sample_size != null ? whole.format(f.provenance.sample_size) : "—"}
                      </td>
                      <td className="py-3 pr-4">
                        <KindMarker kind={f.kind} />
                      </td>
                      <td className="py-3 text-[12px] text-ink-3">
                        {data.overview.status === "ok" && (data.overview as OverviewData).demo ? <DemoChip /> : f.provenance?.source}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>

          <div className="grid gap-6 lg:grid-cols-2">
            <Panel>
              {data.trends.status === "ok" ? (
                <LineChart
                  title="Market sales per quarter"
                  series={[{ key: "sales", label: "Sales", points: data.trends.points.map((p) => ({ x: p.period, y: p.sales })) }]}
                  format={(v) => whole.format(v)}
                  zeroBased
                  caption={`Count of recorded market sales. ${data.trends.demo ? "Demo data." : `Source: ${data.trends.source}.`}`}
                />
              ) : (
                <p className="text-[14px] text-ink-2">{data.trends.message}</p>
              )}
            </Panel>
            <Panel>
              {data.communities.status === "ok" ? (
                <BarChart
                  title="Most active communities"
                  bars={data.communities.communities.slice(0, 10).map((c) => ({ label: c.community, value: c.sales }))}
                  format={(v) => `${whole.format(v)} sales`}
                  caption={`Recorded market sales, ${o.period.start} to ${o.period.end}. ${data.communities.demo ? "Demo data." : ""}`}
                  labelValues="ends"
                />
              ) : (
                <p className="text-[14px] text-ink-2">{data.communities.message}</p>
              )}
            </Panel>
          </div>
        </>
      )}
    </main>
  );
}
