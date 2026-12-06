"use client";

/* Portfolio Simulator: up to 10 properties on your assumptions, then one scenario (rent, vacancy,
   costs, capital growth, interest rate) applied to all of them. Every figure comes from
   POST /investment/portfolio, the backend's deterministic finance engine; this page only collects
   inputs and lays the answer out. Capital growth stays 0% unless you set it. */

import { useEffect, useMemo, useRef, useState } from "react";

import { SERIES } from "@/components/charts/chart-utils";
import LineChart from "@/components/charts/line-chart";
import { KindMarker, PageHeader, Panel } from "@/components/shell/ui";
import {
  NEUTRAL,
  type Num,
  PRESETS,
  type PropertyForm,
  type ScenarioForm,
  type SimOutcome,
  type Totals,
  simulate,
} from "@/lib/portfolio";

const whole = new Intl.NumberFormat("en-AE", { maximumFractionDigits: 0 });
const two = new Intl.NumberFormat("en-AE", { maximumFractionDigits: 2, minimumFractionDigits: 2 });
const aed = (v: number) => `${v < 0 ? "−" : ""}AED ${whole.format(Math.abs(v))}`;
const pct = (v: number | null) => (v == null ? "n/a" : `${two.format(v)}%`);
const compact = (v: number) => {
  const a = Math.abs(v);
  const s = v < 0 ? "−" : "";
  return a >= 1_000_000 ? `${s}AED ${two.format(a / 1_000_000)}M` : a >= 1_000 ? `${s}AED ${whole.format(a / 1_000)}k` : `${s}AED ${whole.format(a)}`;
};

let nextId = 3;
const blank = (n: number): PropertyForm => ({
  id: `p${nextId++}`,
  name: `Property ${n}`,
  price: 1_000_000,
  rent: 70_000,
  vacancy: 5,
  service: 12_000,
  maintenance: 3_000,
  management: 5,
  acquisition: 45_000,
  growth: 0,
  loan: 0,
  rate: 4.5,
  term: 25,
});

/* Example assumptions so the page shows something on first open. They are labelled as yours to
   replace, not market data. */
const EXAMPLES: PropertyForm[] = [
  { ...blank(1), id: "p1", name: "1 bed apartment", price: 750_000, rent: 60_000, service: 9_000, maintenance: 2_500, acquisition: 35_000 },
  {
    ...blank(2),
    id: "p2",
    name: "2 bed apartment, mortgaged",
    price: 1_800_000,
    rent: 120_000,
    service: 30_000,
    maintenance: 4_000,
    acquisition: 80_000,
    loan: 1_200_000,
  },
];

function Field({ label, value, onChange, unit, step = 1, min = 0, max }: { label: string; value: Num; onChange: (v: Num) => void; unit?: string; step?: number; min?: number; max?: number }) {
  return (
    <label className="flex min-w-0 flex-col gap-1 text-[12px] text-ink-2">
      {label}
      <span className="flex items-center gap-1.5 rounded-lg border border-line bg-surface px-2.5 focus-within:border-accent">
        {unit === "AED" && <span className="text-[12px] text-ink-3">AED</span>}
        <input
          type="number"
          inputMode="decimal"
          step={step}
          min={min}
          max={max}
          value={value}
          onChange={(e) => onChange(e.target.value === "" ? "" : e.target.valueAsNumber)}
          className="figures h-9 w-full min-w-0 bg-transparent text-[14px] text-ink outline-none"
        />
        {unit && unit !== "AED" && <span className="text-[12px] text-ink-3">{unit}</span>}
      </span>
    </label>
  );
}

function PropertyCard({ p, n, onChange, onRemove, canRemove }: { p: PropertyForm; n: number; onChange: (p: PropertyForm) => void; onRemove: () => void; canRemove: boolean }) {
  const [more, setMore] = useState(false);
  const set = <K extends keyof PropertyForm>(k: K) => (v: PropertyForm[K]) => onChange({ ...p, [k]: v });
  return (
    <li className="rounded-xl border border-line bg-[color-mix(in_oklab,var(--muted)_45%,white)] p-3.5">
      <div className="flex items-center gap-2">
        <span className="figures grid h-6 w-6 shrink-0 place-items-center rounded-full bg-accent-soft text-[12px] font-[650] text-accent">{n}</span>
        <input
          aria-label={`Property ${n} name`}
          value={p.name}
          maxLength={80}
          onChange={(e) => set("name")(e.target.value)}
          className="h-9 min-w-0 flex-1 rounded-lg bg-transparent px-1.5 text-[15px] font-[600] text-ink outline-none focus:bg-surface"
        />
        {canRemove && (
          <button type="button" onClick={onRemove} aria-label={`Remove ${p.name || `property ${n}`}`} className="h-8 rounded-full px-2.5 text-[13px] text-ink-3 hover:bg-muted hover:text-ink">
            Remove
          </button>
        )}
      </div>
      <div className="mt-2.5 grid grid-cols-2 gap-2.5">
        <Field label="Purchase price" value={p.price} onChange={set("price")} unit="AED" step={10_000} />
        <Field label="Annual rent" value={p.rent} onChange={set("rent")} unit="AED" step={1_000} />
        <Field label="Vacancy" value={p.vacancy} onChange={set("vacancy")} unit="%" step={0.5} max={95} />
        <Field label="Service charges / yr" value={p.service} onChange={set("service")} unit="AED" step={500} />
      </div>
      <button type="button" aria-expanded={more} onClick={() => setMore((m) => !m)} className="mt-2.5 text-[13px] font-[560] text-accent hover:underline">
        {more ? "Fewer inputs" : "Other costs, growth and mortgage"}
      </button>
      {more && (
        <div className="mt-2.5 grid grid-cols-2 gap-2.5">
          <Field label="Maintenance / yr" value={p.maintenance} onChange={set("maintenance")} unit="AED" step={500} />
          <Field label="Management fee" value={p.management} onChange={set("management")} unit="%" step={0.5} max={50} />
          <Field label="Acquisition costs" value={p.acquisition} onChange={set("acquisition")} unit="AED" step={1_000} />
          <Field label="Capital growth / yr" value={p.growth} onChange={set("growth")} unit="%" step={0.5} min={-50} max={50} />
          <Field label="Loan (0 = cash)" value={p.loan} onChange={set("loan")} unit="AED" step={10_000} />
          <Field label="Interest rate" value={p.rate} onChange={set("rate")} unit="%" step={0.05} max={30} />
          <Field label="Loan term" value={p.term} onChange={set("term")} unit="years" min={1} max={35} />
        </div>
      )}
    </li>
  );
}

function Slider({ label, value, onChange, min, max, step, unit, disabled }: { label: string; value: number; onChange: (v: number) => void; min: number; max: number; step: number; unit: string; disabled?: boolean }) {
  const shown = `${value > 0 ? "+" : value < 0 ? "−" : ""}${Math.abs(value)}${unit}`;
  return (
    <label className={`grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1 text-[13px] ${disabled ? "opacity-45" : ""}`}>
      <span className="text-ink-2">{label}</span>
      <span className="figures text-right text-[14px] font-[620] text-ink">{value === 0 ? "No change" : shown}</span>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        disabled={disabled}
        onChange={(e) => onChange(e.target.valueAsNumber)}
        className="col-span-2 h-6 w-full accent-[var(--accent)]"
      />
    </label>
  );
}

type Better = "up" | "down";
const ROWS: { key: keyof Totals; label: string; fmt: (v: number | null) => string; better: Better }[] = [
  { key: "annual_cash_flow_aed", label: "Cash flow, year 1", fmt: (v) => (v == null ? "n/a" : aed(v)), better: "up" },
  { key: "monthly_cash_flow_aed", label: "Cash flow per month", fmt: (v) => (v == null ? "n/a" : aed(v)), better: "up" },
  { key: "gross_yield_pct", label: "Gross yield", fmt: pct, better: "up" },
  { key: "net_yield_pct", label: "Net yield", fmt: pct, better: "up" },
  { key: "cash_on_cash_return_pct", label: "Cash-on-cash return", fmt: pct, better: "up" },
  { key: "cumulative_cash_flow_aed", label: "Cash flow over the period", fmt: (v) => (v == null ? "n/a" : aed(v)), better: "up" },
  { key: "exit_value_aed", label: "Value at exit", fmt: (v) => (v == null ? "n/a" : aed(v)), better: "up" },
  { key: "total_return_aed", label: "Estimated total return", fmt: (v) => (v == null ? "n/a" : aed(v)), better: "up" },
  { key: "total_return_pct", label: "Total return on equity", fmt: pct, better: "up" },
];

function Change({ a, b, fmt, better, isPct }: { a: number | null; b: number | null; fmt: (v: number | null) => string; better: Better; isPct: boolean }) {
  if (a == null || b == null) return <span className="text-ink-3">n/a</span>;
  const d = b - a;
  if (Math.abs(d) < (isPct ? 0.005 : 0.5)) return <span className="text-ink-3">Same</span>;
  const good = better === "up" ? d > 0 : d < 0;
  const text = isPct ? `${two.format(Math.abs(d))} pts` : fmt(Math.abs(d));
  return (
    <span className={good ? "text-ok-ink" : "text-risk"}>
      <span aria-hidden>{d > 0 ? "▲ " : "▼ "}</span>
      <span className="sr-only">{d > 0 ? "up " : "down "}</span>
      {text}
    </span>
  );
}

export default function Portfolio() {
  const [props, setProps] = useState<PropertyForm[]>(EXAMPLES);
  const [scenario, setScenario] = useState<ScenarioForm>(PRESETS[4].scenario);
  const [years, setYears] = useState(5);
  const [out, setOut] = useState<SimOutcome | null>(null);
  const [busy, setBusy] = useState(false);
  const [formulas, setFormulas] = useState(false);
  const seq = useRef(0);

  useEffect(() => {
    const id = ++seq.current;
    const t = setTimeout(async () => {
      setBusy(true);
      const r = await simulate(props, scenario, years);
      if (id === seq.current) {
        setOut(r);
        setBusy(false);
      }
    }, 300);
    return () => clearTimeout(t);
  }, [props, scenario, years]);

  const ok = out?.status === "ok" ? out : null;
  const s = (k: keyof ScenarioForm) => (v: number | boolean) => setScenario((x) => ({ ...x, [k]: v }));

  const chart = useMemo(() => {
    if (!ok) return null;
    const pts = (ys: { year: number; cumulative_cash_flow_aed: number }[]) => [{ x: "Start", y: 0 }, ...ys.map((y) => ({ x: `Year ${y.year}`, y: y.cumulative_cash_flow_aed }))];
    return [
      { key: "base", label: "Your assumptions", color: SERIES[0], points: pts(ok.base.years) },
      ...(ok.scenario_is_neutral ? [] : [{ key: "scenario", label: "Scenario", color: SERIES[2], points: pts(ok.scenario.years) }]),
    ];
  }, [ok]);

  return (
    <main className="mx-auto flex w-full max-w-[1400px] flex-col gap-6 px-[clamp(16px,3vw,40px)] py-8">
      <PageHeader
        title="Portfolio Simulator"
        description="Add the properties you own or are weighing up, then test a scenario across all of them: lower rents, longer vacancies, higher costs, a different growth rate or dearer mortgages. Every figure is calculated by the finance engine from your inputs."
      />
      <div className="grid items-start gap-6 xl:grid-cols-[440px_minmax(0,1fr)]">
        <div className="flex flex-col gap-6">
          <Panel title={`Properties (${props.length} of 10)`} right={<KindMarker kind="assumption" />}>
            <p className="-mt-1 mb-3 text-[12px] leading-[1.5] text-ink-3">
              The two properties below are example assumptions, not market data. Replace them with your own figures, such as your purchase price and your tenancy contract.
            </p>
            <ul className="flex flex-col gap-3">
              {props.map((p, i) => (
                <PropertyCard
                  key={p.id}
                  p={p}
                  n={i + 1}
                  canRemove={props.length > 1}
                  onChange={(np) => setProps((xs) => xs.map((x) => (x.id === p.id ? np : x)))}
                  onRemove={() => setProps((xs) => xs.filter((x) => x.id !== p.id))}
                />
              ))}
            </ul>
            {props.length < 10 && (
              <button
                type="button"
                onClick={() => setProps((xs) => [...xs, blank(xs.length + 1)])}
                className="mt-3 h-10 w-full rounded-full border border-dashed border-line text-[14px] font-[560] text-accent hover:border-accent"
              >
                Add a property
              </button>
            )}
            <label className="mt-4 flex items-center justify-between gap-3 text-[13px] text-ink-2">
              Holding period, all properties
              <select value={years} onChange={(e) => setYears(Number(e.target.value))} className="h-9 rounded-lg border border-line bg-surface px-2 text-[14px] text-ink">
                {[1, 2, 3, 5, 7, 10, 15, 20].map((y) => (
                  <option key={y} value={y}>
                    {y} {y === 1 ? "year" : "years"}
                  </option>
                ))}
              </select>
            </label>
          </Panel>
        </div>

        <div className="flex min-w-0 flex-col gap-6">
          <Panel title="Scenario" right={<span className="text-[12px] text-ink-3">Applied to every property</span>}>
            <div className="mb-4 flex flex-wrap gap-2" role="group" aria-label="Scenario presets">
              {PRESETS.map((pr) => {
                const on = JSON.stringify(pr.scenario) === JSON.stringify(scenario);
                return (
                  <button
                    key={pr.label}
                    type="button"
                    aria-pressed={on}
                    onClick={() => setScenario(pr.scenario)}
                    className={`h-8 rounded-full px-3 text-[13px] font-[560] transition-colors ${on ? "bg-accent text-white" : "bg-muted text-ink-2 hover:text-ink"}`}
                  >
                    {pr.label}
                  </button>
                );
              })}
              <button type="button" onClick={() => setScenario(NEUTRAL)} className="h-8 rounded-full px-3 text-[13px] font-[560] text-accent hover:underline">
                Reset
              </button>
            </div>
            <div className="grid gap-x-8 gap-y-3 md:grid-cols-2">
              <Slider label="Rents" value={scenario.rent} onChange={s("rent")} min={-50} max={50} step={1} unit="%" />
              <Slider label="Vacancy" value={scenario.vacancy} onChange={s("vacancy")} min={-20} max={40} step={1} unit=" pts" />
              <Slider label="Service charges and maintenance" value={scenario.expenses} onChange={s("expenses")} min={-50} max={100} step={5} unit="%" />
              <Slider label="Mortgage interest rate" value={scenario.rate} onChange={s("rate")} min={-3} max={5} step={0.25} unit=" pts" />
              <div className="flex flex-col gap-1 md:col-span-2">
                <label className="flex items-center gap-2 text-[13px] text-ink-2">
                  <input type="checkbox" checked={scenario.growthOn} onChange={(e) => s("growthOn")(e.target.checked)} className="h-4 w-4 accent-[var(--accent)]" />
                  Replace every property&apos;s capital growth with
                </label>
                <Slider label="Capital growth per year" value={scenario.growth} onChange={s("growth")} min={-10} max={10} step={0.5} unit="%" disabled={!scenario.growthOn} />
              </div>
            </div>
          </Panel>

          {out && out.status !== "ok" && (
            <p role="alert" className="rounded-xl border border-line bg-surface p-4 text-[14px] text-sand-ink">
              {out.status === "unreachable" ? "The PropIntel API is not reachable, so nothing can be calculated. Start the API and this page updates." : out.message}
            </p>
          )}

          {ok && (
            <>
              <Panel
                title="Portfolio results"
                right={
                  <span className="flex items-center gap-3 text-[12px] text-ink-3">
                    {busy && <span>Updating…</span>}
                    <KindMarker kind="calculated" />
                  </span>
                }
              >
                <div className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
                  {[
                    ["Properties", whole.format(ok.base.totals.properties)],
                    ["Purchase prices", compact(ok.base.totals.purchase_price_aed)],
                    ["Total acquisition cost", compact(ok.base.totals.total_acquisition_cost_aed)],
                    ["Your equity", compact(ok.base.totals.equity_invested_aed)],
                  ].map(([k, v]) => (
                    <div key={k} className="rounded-xl bg-muted/70 px-3.5 py-3">
                      <p className="figures text-[18px] font-[650] text-ink">{v}</p>
                      <p className="text-[12px] text-ink-3">{k}</p>
                    </div>
                  ))}
                </div>
                <div className="overflow-x-auto">
                  <table className="figures w-full text-[13px] sm:min-w-[520px] sm:text-[14px]">
                    <caption className="sr-only">Portfolio totals under your assumptions and under the scenario</caption>
                    <thead>
                      <tr className="border-b border-line text-left text-[12px] text-ink-3">
                        <th className="py-2 font-[560]">Figure</th>
                        <th className="py-2 text-right font-[560]">
                          <span className="mr-1.5 inline-block h-2 w-2 rounded-full" style={{ background: SERIES[0] }} aria-hidden />
                          Your assumptions
                        </th>
                        <th className="py-2 text-right font-[560]">
                          <span className="mr-1.5 inline-block h-2 w-2 rounded-full" style={{ background: SERIES[2] }} aria-hidden />
                          Scenario
                        </th>
                        <th className="hidden py-2 text-right font-[560] sm:table-cell">Change</th>
                      </tr>
                    </thead>
                    <tbody>
                      {ROWS.map((r) => {
                        const a = ok.base.totals[r.key] as number | null;
                        const b = ok.scenario.totals[r.key] as number | null;
                        return (
                          <tr key={r.key} className="border-b border-line/70 last:border-0">
                            <th scope="row" className="py-2.5 text-left font-[500] text-ink-2" title={ok.formulas[r.key]}>
                              {r.label}
                            </th>
                            <td className="py-2.5 text-right text-ink">{r.fmt(a)}</td>
                            <td className="py-2.5 text-right font-[620] text-ink">{r.fmt(b)}</td>
                            <td className="hidden py-2.5 text-right text-[13px] sm:table-cell">
                              <Change a={a} b={b} fmt={r.fmt} better={r.better} isPct={r.key.endsWith("_pct")} />
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
                {ok.warnings.length > 0 && (
                  <ul className="mt-4 flex flex-col gap-1.5 rounded-xl border border-[color-mix(in_oklab,var(--sand)_55%,white)] bg-[color-mix(in_oklab,var(--sand)_10%,white)] p-3.5 text-[13px] leading-[1.5] text-sand-ink">
                    {ok.warnings.map((w) => (
                      <li key={w}>{w}</li>
                    ))}
                  </ul>
                )}
              </Panel>

              {chart && (
                <Panel>
                  <LineChart
                    title="Cumulative cash flow, whole portfolio"
                    series={chart}
                    format={compact}
                    baseline={0}
                    baselineLabel="Break-even"
                    caption="Rent collected minus running costs and mortgage payments, added up year by year. Sale proceeds are not included."
                  />
                </Panel>
              )}

              <Panel title="By property">
                <div className="overflow-x-auto">
                  <table className="figures w-full sm:min-w-[520px] text-[13px]">
                    <caption className="sr-only">Each property under your assumptions and under the scenario</caption>
                    <thead>
                      <tr className="border-b border-line text-left text-[12px] text-ink-3">
                        <th className="py-2 font-[560]">Property</th>
                        <th className="py-2 text-right font-[560]">Net yield</th>
                        <th className="py-2 text-right font-[560]">Cash flow / month</th>
                        <th className="hidden py-2 text-right font-[560] sm:table-cell">Break-even occupancy</th>
                        <th className="hidden py-2 text-right font-[560] sm:table-cell">Total return</th>
                      </tr>
                    </thead>
                    <tbody>
                      {ok.properties.map((p, i) => (
                        <tr key={i} className="border-b border-line/70 align-top last:border-0">
                          <th scope="row" className="py-2.5 pr-3 text-left font-[560] text-ink">
                            {p.name}
                            {p.scenario_notes.length > 0 && <span className="block text-[12px] font-[400] text-sand-ink">Scenario: {p.scenario_notes.join("; ")}</span>}
                          </th>
                          {(["net_yield_pct", "monthly_cash_flow_aed", "break_even_occupancy_pct", "total_return_aed"] as const).map((k) => {
                            const f = k.endsWith("_pct") ? pct : (v: number | null) => (v == null ? "n/a" : aed(v));
                            const neg = (p.scenario[k] ?? 0) < 0 && k !== "break_even_occupancy_pct";
                            return (
                              <td key={k} className={`py-2.5 text-right ${k === "break_even_occupancy_pct" || k === "total_return_aed" ? "hidden sm:table-cell" : ""}`}>
                                <span className={neg ? "font-[620] text-risk" : "text-ink"}>{f(p.scenario[k])}</span>
                                {!ok.scenario_is_neutral && <span className="block text-[12px] text-ink-3">was {f(p.base[k])}</span>}
                              </td>
                            );
                          })}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <p className="mt-2 text-[12px] text-ink-3">{ok.scenario_is_neutral ? "No scenario applied: figures are on your assumptions." : "Large figures are under the scenario; “was” shows your assumptions."}</p>
              </Panel>

              <div className="text-[12px] leading-[1.55] text-ink-3">
                <button type="button" aria-expanded={formulas} onClick={() => setFormulas((f) => !f)} className="font-[560] text-accent hover:underline">
                  {formulas ? "Hide formulas" : "Show formulas"}
                </button>
                {formulas && (
                  <dl className="mt-2 grid gap-x-4 gap-y-1 sm:grid-cols-[220px_1fr]">
                    {Object.entries(ok.formulas).map(([k, v]) => (
                      <div key={k} className="contents">
                        <dt className="text-ink-2">{k.replace(/_(aed|pct)$/, "").replaceAll("_", " ")}</dt>
                        <dd>{v}</dd>
                      </div>
                    ))}
                  </dl>
                )}
                <p className="mt-2">
                  Calculated by {ok.engine}, no AI involved. {ok.disclaimer}
                </p>
              </div>
            </>
          )}
        </div>
      </div>
    </main>
  );
}
