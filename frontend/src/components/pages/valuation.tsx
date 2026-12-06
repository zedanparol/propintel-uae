"use client";

/* Property Valuation: a model estimate with its range, reliability, comparable-sale count and
   main factors. With an asking price, the price is placed below / within / above the range
   (design plan 3: shape + label, never colour alone, never "undervalued" without the range). */

import Link from "next/link";
import { useEffect, useState } from "react";

import { DemoBanner, DemoChip, KindMarker, PageHeader, Panel, useDemo } from "@/components/shell/ui";
import { DEMO_DATA } from "@/lib/communities";
import { getCommunities } from "@/lib/market";
import { type Valuation as V, type ValuationOutcome, type ValuationRequest, demoValuation, predict, priceSignal } from "@/lib/valuation";

const whole = new Intl.NumberFormat("en-AE", { maximumFractionDigits: 0 });
const SQFT_PER_SQM = 10.7639;
const BEDS = [
  { v: 0, l: "Studio" },
  { v: 1, l: "1 bedroom" },
  { v: 2, l: "2 bedrooms" },
  { v: 3, l: "3 bedrooms" },
  { v: 4, l: "4 bedrooms" },
  { v: 5, l: "5 or more" },
];

const TONE = {
  ok: { ink: "text-ok-ink", fill: "var(--ok)", shape: "M6 9 L1 2 L11 2 Z" }, // down triangle
  warn: { ink: "text-warn-ink", fill: "var(--warn)", shape: "M6 1 L11 6 L6 11 L1 6 Z" }, // diamond
  risk: { ink: "text-risk", fill: "var(--risk)", shape: "M6 2 L11 9 L1 9 Z" }, // up triangle
};

function RangeBar({ v, price }: { v: V; price: number | null }) {
  if (!v.interval) return null;
  const { value_low_aed: low, value_high_aed: high } = v.interval;
  const est = v.estimated_value.value ?? (low + high) / 2;
  const pts = [low, high, est, ...(price ? [price] : [])];
  const min = Math.min(...pts) * 0.96;
  const max = Math.max(...pts) * 1.04;
  const at = (x: number) => `${((x - min) / (max - min)) * 100}%`;
  return (
    <div className="mt-5" aria-hidden>
      <div className="relative h-10">
        <div className="absolute top-4 h-2 w-full rounded-full bg-muted" />
        <div className="absolute top-4 h-2 rounded-full bg-[#BBD0EC]" style={{ left: at(low), width: `calc(${at(high)} - ${at(low)})` }} />
        <div className="absolute top-2.5 h-5 w-[3px] -translate-x-1/2 rounded-full bg-accent" style={{ left: at(est) }} />
        {price != null && (
          <div className="absolute top-0 -translate-x-1/2" style={{ left: at(price) }}>
            <svg width="14" height="14" viewBox="0 0 12 12">
              <path d="M1 2 L11 2 L6 10 Z" fill="#1B1F2A" />
            </svg>
          </div>
        )}
      </div>
      <div className="figures flex justify-between text-[11px] text-ink-3">
        <span>AED {whole.format(low)}</span>
        <span>AED {whole.format(high)}</span>
      </div>
    </div>
  );
}

export default function Valuation() {
  const [demo, setDemo] = useDemo();
  const [names, setNames] = useState<string[]>([]);
  const [form, setForm] = useState({ community: "", type: "Unit" as "Unit" | "Villa", beds: 2, size: 1200, unit: "sqft" as "sqft" | "sqm", status: "ready", parking: true, price: "" as number | "" });
  const [outcome, setOutcome] = useState<ValuationOutcome | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    getCommunities(0, 300).then((c) => setNames(c.status === "ok" ? c.communities.map((x) => x.community) : DEMO_DATA.communities.map((x) => x.name)));
  }, []);

  const request = (): ValuationRequest => ({
    community: form.community.trim(),
    property_type: form.type,
    bedrooms: form.beds,
    size_sqft: form.unit === "sqft" ? form.size : form.size * SQFT_PER_SQM,
    registration_type: form.status as "ready" | "off_plan",
    has_parking: form.parking,
  });

  const run = async () => {
    if (form.community.trim().length < 2 || !(form.size > 0)) return;
    setBusy(true);
    setOutcome(demo ? { status: "ok", data: demoValuation(request()) } : await predict(request()));
    setBusy(false);
  };

  const v = outcome?.status === "ok" ? outcome.data : null;
  const signal = v && form.price !== "" ? priceSignal(form.price, v) : null;
  const reportHref = (() => {
    const q = new URLSearchParams({ community: form.community, type: form.type, beds: String(form.beds), size: String(Math.round(request().size_sqft)) });
    if (form.price !== "") q.set("price", String(form.price));
    return `/reports?${q}`;
  })();

  return (
    <main className="mx-auto flex w-full max-w-[1240px] flex-col gap-6 px-[clamp(16px,3vw,40px)] py-8">
      <PageHeader
        title="Property Valuation"
        description="A model estimate of a property's value from registered sales, with its range and how reliable it is. Not an official or certified valuation."
        right={demo ? <DemoChip /> : <KindMarker kind="estimate" />}
      />
      {demo && <DemoBanner onExit={() => (setDemo(false), setOutcome(null))} />}
      <div className="grid items-start gap-6 lg:grid-cols-[380px_minmax(0,1fr)]">
        <Panel title="The property">
          <form
            className="flex flex-col gap-4"
            onSubmit={(e) => {
              e.preventDefault();
              run();
            }}
          >
            <label className="flex flex-col gap-1.5 text-[13px] text-ink-2">
              Community (DLD area name)
              <input
                list="communities"
                required
                minLength={2}
                value={form.community}
                onChange={(e) => setForm({ ...form, community: e.target.value })}
                placeholder="e.g. Dubai Marina"
                className="h-11 rounded-xl border border-line bg-surface px-3 text-[15px] text-ink outline-none focus:border-accent"
              />
              <datalist id="communities">
                {names.map((n) => (
                  <option key={n} value={n} />
                ))}
              </datalist>
            </label>
            <div role="radiogroup" aria-label="Property type" className="flex gap-1 rounded-full bg-muted p-1">
              {(["Unit", "Villa"] as const).map((t) => (
                <button
                  key={t}
                  type="button"
                  role="radio"
                  aria-checked={form.type === t}
                  onClick={() => setForm({ ...form, type: t })}
                  className={`h-9 flex-1 rounded-full text-[14px] ${form.type === t ? "bg-surface font-[560] text-ink shadow-[var(--shadow-1)]" : "text-ink-2"}`}
                >
                  {t === "Unit" ? "Apartment" : "Villa or townhouse"}
                </button>
              ))}
            </div>
            <div className="grid grid-cols-2 gap-3">
              <label className="flex flex-col gap-1.5 text-[13px] text-ink-2">
                Bedrooms
                <select value={form.beds} onChange={(e) => setForm({ ...form, beds: Number(e.target.value) })} className="h-11 rounded-xl border border-line bg-surface px-3 text-[15px] text-ink">
                  {BEDS.map((b) => (
                    <option key={b.v} value={b.v}>
                      {b.l}
                    </option>
                  ))}
                </select>
              </label>
              <label className="flex flex-col gap-1.5 text-[13px] text-ink-2">
                Status
                <select value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })} className="h-11 rounded-xl border border-line bg-surface px-3 text-[15px] text-ink">
                  <option value="ready">Ready</option>
                  <option value="off_plan">Off-plan</option>
                </select>
              </label>
            </div>
            <label className="flex flex-col gap-1.5 text-[13px] text-ink-2">
              Size
              <span className="flex items-center gap-2 rounded-xl border border-line bg-surface pl-3 pr-1 focus-within:border-accent">
                <input
                  type="number"
                  min={1}
                  required
                  value={form.size}
                  onChange={(e) => setForm({ ...form, size: e.target.valueAsNumber })}
                  className="figures h-11 w-full bg-transparent text-[15px] text-ink outline-none"
                />
                <select aria-label="Size unit" value={form.unit} onChange={(e) => setForm({ ...form, unit: e.target.value as "sqft" | "sqm" })} className="h-9 rounded-lg bg-muted px-2 text-[13px]">
                  <option value="sqft">sq ft</option>
                  <option value="sqm">sq m</option>
                </select>
              </span>
            </label>
            <label className="flex items-center gap-2 text-[14px] text-ink-2">
              <input type="checkbox" checked={form.parking} onChange={(e) => setForm({ ...form, parking: e.target.checked })} className="h-4 w-4 accent-[var(--accent)]" />
              Has parking
            </label>
            <label className="flex flex-col gap-1.5 text-[13px] text-ink-2">
              Asking or offer price (optional)
              <span className="flex items-center gap-2 rounded-xl border border-line bg-surface px-3 focus-within:border-accent">
                <span className="text-ink-3">AED</span>
                <input
                  type="number"
                  min={0}
                  step={10000}
                  value={form.price}
                  placeholder="To compare with the range"
                  onChange={(e) => setForm({ ...form, price: e.target.value === "" ? "" : e.target.valueAsNumber })}
                  className="figures h-11 w-full bg-transparent text-[15px] text-accent outline-none"
                />
              </span>
            </label>
            <button
              type="submit"
              disabled={busy || form.community.trim().length < 2}
              className="h-12 rounded-full bg-accent text-[15px] font-[560] text-white transition-transform duration-150 ease-[var(--ease-out)] active:scale-[0.97] disabled:opacity-40"
            >
              {busy ? "Estimating…" : "Estimate the value"}
            </button>
          </form>
        </Panel>

        <div className="flex flex-col gap-6" aria-live="polite">
          {!outcome && (
            <Panel>
              <p className="text-[15px] leading-[1.6] text-ink-2">
                Enter a community, type, bedrooms and size. The estimate comes from a model trained on registered DLD sales and is shown with
                its range, the number of comparable sales and what moved it most.
              </p>
            </Panel>
          )}
          {outcome && outcome.status !== "ok" && (
            <Panel>
              <p className="text-[12px] font-[650] uppercase tracking-[0.08em] text-sand-ink">
                {outcome.status === "no_model" ? "No model yet" : outcome.status === "too_few" ? "Not enough comparable sales" : outcome.status === "unreachable" ? "API not reachable" : "Check the inputs"}
              </p>
              <p className="mt-2 text-[15px] leading-[1.6] text-ink-2">{outcome.message}</p>
              {outcome.status === "no_model" && (
                <>
                  <ol className="mt-3 list-decimal pl-5 text-[14px] leading-[1.7] text-ink-2">
                    <li>Import the DLD Transactions file (data/inbox, then ingest-inbox).</li>
                    <li>
                      Train and evaluate: <code className="rounded bg-muted px-1">python -m app.cli train-valuation</code>. The model is used only if its
                      measured accuracy is good enough.
                    </li>
                  </ol>
                  <button
                    type="button"
                    onClick={() => {
                      setDemo(true);
                      setOutcome({ status: "ok", data: demoValuation(request()) });
                    }}
                    className="mt-4 h-10 rounded-full border border-line bg-surface px-4 text-[14px] font-[560] text-accent hover:bg-muted"
                  >
                    Preview with Demo data
                  </button>
                </>
              )}
            </Panel>
          )}
          {v && (
            <>
              <Panel right={v.demo ? <DemoChip /> : <KindMarker kind="estimate" />} title="Estimated value">
                <p className="text-[clamp(36px,4vw,52px)] font-[620] leading-none tracking-[-0.01em] text-ink">AED {whole.format(v.estimated_value.value ?? 0)}</p>
                <p className="mt-2 text-[14px] text-ink-2">
                  AED {whole.format(v.estimated_price_per_sqft.value ?? 0)} per sq ft ·{" "}
                  {v.interval
                    ? `${Math.round(v.interval.level * 100)}% range AED ${whole.format(v.interval.value_low_aed)} to ${whole.format(v.interval.value_high_aed)}`
                    : v.interval_note}
                </p>
                <RangeBar v={v} price={form.price === "" ? null : form.price} />
                {signal && (
                  <p className={`mt-4 flex items-start gap-2 text-[14px] ${TONE[signal.tone].ink}`}>
                    <svg width="14" height="14" viewBox="0 0 12 12" className="mt-[3px] shrink-0" aria-hidden>
                      <path d={TONE[signal.tone].shape} fill={TONE[signal.tone].fill} />
                    </svg>
                    <span>
                      <b>{signal.label}:</b> {signal.text}
                    </span>
                  </p>
                )}
                <dl className="figures mt-5 grid grid-cols-2 gap-3 text-[14px] sm:grid-cols-4">
                  {[
                    ["Reliability", v.reliability[0].toUpperCase() + v.reliability.slice(1)],
                    ["Comparable sales", whole.format(v.comparable_sales)],
                    ["Model", v.model_version],
                    ["Data as of", v.as_of],
                  ].map(([k, val]) => (
                    <div key={k} className="flex flex-col-reverse rounded-xl bg-muted p-3">
                      <dt className="text-[12px] text-ink-3">{k}</dt>
                      <dd className="font-[600] text-ink">{val}</dd>
                    </div>
                  ))}
                </dl>
                {v.interval && (
                  <p className="mt-3 text-[12px] text-ink-3">
                    The range is a split-conformal interval; on held-out sales it contained the real price {Math.round(v.interval.measured_holdout_coverage * 100)}% of the time.
                  </p>
                )}
              </Panel>
              <Panel title="What moved the estimate most">
                <ul className="flex flex-col gap-2">
                  {v.main_factors.map((f) => {
                    const w = Math.min(100, Math.abs(f.effect_pct) * 4);
                    return (
                      <li key={f.factor} className="grid grid-cols-[minmax(0,1fr)_120px_70px] items-center gap-3 text-[14px]">
                        <span className="text-ink">{f.factor}</span>
                        <span className="relative h-2 rounded-full bg-muted">
                          <span className="absolute inset-y-0 left-0 rounded-full bg-[#3364A3]" style={{ width: `${w}%` }} />
                        </span>
                        <span className="figures text-right text-ink-2">
                          {f.direction === "raises" ? "+" : "−"}
                          {Math.abs(f.effect_pct)}%
                        </span>
                      </li>
                    );
                  })}
                </ul>
                <p className="mt-3 text-[12px] text-ink-3">SHAP contributions of the model for this property. {v.disclaimer}</p>
              </Panel>
              <div className="flex flex-wrap gap-2">
                <Link href={reportHref} className="inline-flex h-11 items-center rounded-full bg-accent px-5 text-[14px] font-[560] text-white transition-transform duration-150 ease-[var(--ease-out)] active:scale-[0.97]">
                  Create a PDF report
                </Link>
                <Link
                  href={`/analyst?q=${encodeURIComponent(`Is AED ${form.price || v.estimated_value.value} a fair price for a ${form.beds} bedroom ${form.type === "Unit" ? "apartment" : "villa"} in ${form.community}?`)}`}
                  className="inline-flex h-11 items-center rounded-full border border-line bg-surface px-5 text-[14px] font-[560] text-accent hover:bg-muted"
                >
                  Ask the analyst
                </Link>
              </div>
            </>
          )}
        </div>
      </div>
    </main>
  );
}
