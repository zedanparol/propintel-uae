"use client";

/* Inflation Analysis: UAE consumer prices from the World Bank (imported records), annual
   inflation, and a calculator that restates a past amount in a later year's money through the
   backend (/economics/cpi/adjust). The CPI is general inflation, not a property price index. */

import { useEffect, useMemo, useState } from "react";

import BarChart from "@/components/charts/bar-chart";
import LineChart from "@/components/charts/line-chart";
import { KindMarker, Loading, PageHeader, Panel, Unavailable } from "@/components/shell/ui";
import { type Cpi, type CpiAdjustment, type Unavailable as U, adjustForCpi, getCpi } from "@/lib/market";

const two = new Intl.NumberFormat("en-AE", { maximumFractionDigits: 2 });
const whole = new Intl.NumberFormat("en-AE", { maximumFractionDigits: 0 });

export default function Inflation() {
  const [cpi, setCpi] = useState<Cpi | U | null>(null);
  const [amount, setAmount] = useState(1_000_000);
  const [from, setFrom] = useState("2015");
  const [to, setTo] = useState("");
  const [result, setResult] = useState<CpiAdjustment | U | null>(null);

  useEffect(() => {
    getCpi().then(setCpi);
  }, []);

  const index = cpi?.status === "ok" ? cpi.series.find((s) => s.key === "world_bank_fp_cpi_totl") : undefined;
  const rate = cpi?.status === "ok" ? cpi.series.find((s) => s.key === "world_bank_fp_cpi_totl_zg") : undefined;
  const years = useMemo(() => index?.points.map((p) => p.period) ?? [], [index]);
  const latest = years[years.length - 1] ?? "";
  const reference = to || latest;

  useEffect(() => {
    if (!index || !from || !reference || amount <= 0) return;
    let live = true;
    const t = setTimeout(() => adjustForCpi(amount, from, reference).then((r) => live && setResult(r)), 250);
    return () => {
      live = false;
      clearTimeout(t);
    };
  }, [amount, from, reference, index]);

  const change = index && index.points.length > 1 ? (index.points[index.points.length - 1].value / index.points[0].value - 1) * 100 : null;

  return (
    <main className="mx-auto flex w-full max-w-[1240px] flex-col gap-6 px-[clamp(16px,3vw,40px)] py-8">
      <PageHeader
        title="Inflation Analysis"
        description="UAE consumer prices over time, and what a past price is worth in a later year's money. General inflation, not a property price index."
        right={<KindMarker kind="record" />}
      />
      {!cpi ? (
        <Loading label="Loading consumer prices" />
      ) : cpi.status !== "ok" || !index ? (
        <Unavailable status={cpi.status === "ok" ? "unavailable" : cpi.status} message={cpi.status === "ok" ? "No CPI series imported." : cpi.message} what="Inflation needs the World Bank CPI series" />
      ) : (
        <>
          <div className="grid gap-6 lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
            <Panel>
              <LineChart
                title={`UAE consumer price index (${index.base})`}
                series={[{ key: "cpi", label: index.label, points: index.points.map((p) => ({ x: p.period, y: p.value })) }]}
                format={(v) => two.format(v)}
                baseline={100}
                baselineLabel={index.base ?? undefined}
                caption={`${index.source}. ${index.licence}. Version ${index.dataset_version}. ${change != null ? `Up ${two.format(change)}% from ${index.points[0].period} to ${latest}.` : ""}`}
              />
            </Panel>
            <Panel title="What a past price is worth today">
              <form className="grid gap-3" onSubmit={(e) => e.preventDefault()}>
                <label className="flex flex-col gap-1 text-[13px] text-ink-2">
                  Amount
                  <span className="flex items-center gap-2 rounded-xl border border-line bg-surface px-3 focus-within:border-accent">
                    <span className="text-ink-3">AED</span>
                    <input
                      type="number"
                      min={1}
                      step={1000}
                      value={amount}
                      onChange={(e) => setAmount(Number.isFinite(e.target.valueAsNumber) ? e.target.valueAsNumber : 0)}
                      className="figures h-11 w-full bg-transparent text-[16px] text-accent outline-none"
                    />
                  </span>
                </label>
                <div className="grid grid-cols-2 gap-3">
                  <label className="flex flex-col gap-1 text-[13px] text-ink-2">
                    Paid in
                    <select value={from} onChange={(e) => setFrom(e.target.value)} className="h-11 rounded-xl border border-line bg-surface px-3 text-[15px] text-ink">
                      {years.map((y) => (
                        <option key={y}>{y}</option>
                      ))}
                    </select>
                  </label>
                  <label className="flex flex-col gap-1 text-[13px] text-ink-2">
                    In the money of
                    <select value={reference} onChange={(e) => setTo(e.target.value)} className="h-11 rounded-xl border border-line bg-surface px-3 text-[15px] text-ink">
                      {years.map((y) => (
                        <option key={y}>{y}</option>
                      ))}
                    </select>
                  </label>
                </div>
              </form>
              <div className="mt-4 rounded-xl bg-muted p-4" aria-live="polite">
                {!result ? (
                  <p className="text-[14px] text-ink-3">Calculating…</p>
                ) : "real_aed" in result ? (
                  <>
                    <p className="figures text-[28px] font-[620] leading-tight text-ink">AED {whole.format(result.real_aed)}</p>
                    <p className="mt-1 text-[13px] text-ink-2">
                      AED {whole.format(result.nominal_aed)} in {from} has the purchasing power of this amount in {reference}.
                    </p>
                    <div className="mt-3 flex flex-wrap items-center gap-3 text-[12px] text-ink-3">
                      <KindMarker kind="calculated" />
                      <span>
                        = {result.formula} (CPI {two.format(result.cpi_reference)} / {two.format(result.cpi_period)})
                      </span>
                    </div>
                    <p className="mt-2 text-[12px] leading-[1.5] text-ink-3">{result.note}</p>
                  </>
                ) : (
                  <p className="text-[14px] text-sand-ink">{result.message}</p>
                )}
              </div>
              <p className="mt-3 flex items-center gap-2 text-[12px] text-ink-3">
                <KindMarker kind="assumption" /> The amount and years are yours.
              </p>
            </Panel>
          </div>
          {rate && (
            <Panel>
              <BarChart
                title="UAE inflation, consumer prices (% per year)"
                orientation="vertical"
                bars={rate.points.map((p) => ({ label: `’${p.period.slice(2)}`, value: p.value, note: p.period }))}
                format={(v) => `${two.format(v)}%`}
                height={260}
                caption={`${rate.source}. ${rate.licence}. Bars below zero are years when consumer prices fell.`}
              />
            </Panel>
          )}
        </>
      )}
    </main>
  );
}
