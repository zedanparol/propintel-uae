"use client";

/* Yield calculator. Every input is labelled "Your assumption"; every result comes from the
   backend's deterministic finance engine (POST /api/v1/investment/analyse) and is labelled
   "Calculated" with its formula. Nothing is computed here, so the page and the API can never
   disagree. When the API is down the results say so instead of showing numbers. */

import { useEffect, useState } from "react";

import { API } from "@/lib/api";
import { aed } from "@/lib/communities";

interface Figure {
  label: string;
  value: number | null;
  unit: string;
  kind: string;
  formula?: string | null;
}
interface Result {
  results: Record<string, Figure>;
  warnings: string[];
  disclaimer: string;
  engine: string;
}

type Field = { key: string; label: string; unit: "AED" | "%" | "years"; min: number; max: number; step: number };

const FIELDS: Field[] = [
  { key: "price", label: "Purchase price", unit: "AED", min: 200_000, max: 20_000_000, step: 10_000 },
  { key: "rent", label: "Annual rent", unit: "AED", min: 10_000, max: 2_000_000, step: 1_000 },
  { key: "service", label: "Service charges per year", unit: "AED", min: 0, max: 300_000, step: 500 },
  { key: "maintenance", label: "Maintenance per year", unit: "AED", min: 0, max: 200_000, step: 500 },
  { key: "vacancy", label: "Vacancy", unit: "%", min: 0, max: 50, step: 0.5 },
  { key: "management", label: "Management fee (share of rent)", unit: "%", min: 0, max: 20, step: 0.5 },
  { key: "acquisition", label: "Acquisition costs (fees, commission)", unit: "AED", min: 0, max: 2_000_000, step: 1_000 },
  { key: "loan", label: "Loan amount (0 for cash)", unit: "AED", min: 0, max: 16_000_000, step: 10_000 },
  { key: "rate", label: "Interest rate", unit: "%", min: 0, max: 15, step: 0.05 },
  { key: "term", label: "Loan term", unit: "years", min: 1, max: 30, step: 1 },
];

// Example starting values only: a visitor's assumptions, not market figures.
const EXAMPLE: Record<string, number> = {
  price: 1_400_000,
  rent: 95_000,
  service: 18_000,
  maintenance: 4_000,
  vacancy: 5,
  management: 5,
  acquisition: 60_000,
  loan: 0,
  rate: 4.5,
  term: 25,
};

const SHOWN = ["gross_yield_pct", "net_yield_pct", "monthly_cash_flow_aed", "break_even_occupancy_pct", "cash_on_cash_return_pct", "total_acquisition_cost_aed"];

function format(key: string, f: Figure) {
  if (f.value == null) return key === "cash_on_cash_return_pct" ? "Only with a loan" : "Not defined";
  if (f.unit === "%") return `${f.value.toFixed(2)}%`;
  if (f.unit === "AED/month") return `AED ${aed.format(f.value)} / month`;
  return `AED ${aed.format(f.value)}`;
}

export default function YieldCalculator() {
  const [v, setV] = useState(EXAMPLE);
  const [result, setResult] = useState<Result | null>(null);
  const [state, setState] = useState<"loading" | "ok" | "unavailable" | "invalid">("loading");
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    const ctrl = new AbortController();
    const t = setTimeout(async () => {
      const a = (value: number) => ({ value, kind: "assumption" });
      const body = {
        purchase_price_aed: a(v.price),
        annual_rent_aed: a(v.rent),
        service_charges_aed: a(v.service),
        maintenance_aed: a(v.maintenance),
        vacancy_rate: a(v.vacancy / 100),
        management_fee_rate: a(v.management / 100),
        acquisition_costs_aed: a(v.acquisition),
        financing: v.loan > 0 ? { loan_amount_aed: v.loan, interest_rate_annual: v.rate / 100, term_years: v.term } : null,
      };
      try {
        const res = await fetch(`${API}/api/v1/investment/analyse`, {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify(body),
          signal: ctrl.signal,
        });
        if (res.status === 422 || res.status === 400) {
          const err = await res.json().catch(() => null);
          setState("invalid");
          setMessage(err?.error?.message ?? err?.detail?.[0]?.msg ?? "These inputs cannot be calculated.");
          return;
        }
        if (!res.ok) throw new Error(String(res.status));
        setResult(await res.json());
        setState("ok");
        setMessage(null);
      } catch (e) {
        if ((e as Error).name === "AbortError") return;
        setState("unavailable");
      }
    }, 300);
    return () => {
      clearTimeout(t);
      ctrl.abort();
    };
  }, [v]);

  const fields = FIELDS.filter((f) => v.loan > 0 || (f.key !== "rate" && f.key !== "term"));

  return (
    <div className="grid gap-6 lg:grid-cols-[1.1fr_1fr]">
      <form className="glass grid gap-x-6 gap-y-4 p-5 sm:grid-cols-2" onSubmit={(e) => e.preventDefault()} aria-label="Your assumptions">
        <p className="text-[13px] text-ink-3 sm:col-span-2">
          <span className="mr-2 rounded-full bg-muted px-2 py-0.5 text-[12px] font-[560] text-ink-2">Your assumption</span>
          Every input below. The starting values are an example, not market figures.
        </p>
        {fields.map((f) => (
          <label key={f.key} className="flex flex-col gap-1.5 text-[13px] text-ink-2">
            {f.label}
            <span className="flex items-center gap-2 rounded-xl border border-line bg-surface px-3 focus-within:border-accent">
              {f.unit === "AED" && <span className="text-ink-3">AED</span>}
              <input
                type="number"
                inputMode="decimal"
                min={f.min}
                max={f.max}
                step={f.step}
                value={v[f.key]}
                onChange={(e) => {
                  const n = e.target.valueAsNumber;
                  setV((old) => ({ ...old, [f.key]: Number.isFinite(n) ? n : 0 }));
                }}
                className="figures h-11 w-full bg-transparent text-[16px] text-ink outline-none"
              />
              {f.unit !== "AED" && <span className="text-ink-3">{f.unit}</span>}
            </span>
          </label>
        ))}
      </form>

      <div className="glass flex flex-col p-5" aria-live="polite">
        <div className="flex items-center justify-between">
          <h3 className="wdth-condensed text-[18px] font-[600]">Results</h3>
          <span className="rounded-full bg-accent-soft px-2 py-0.5 text-[12px] font-[560] text-accent">Calculated</span>
        </div>
        {state === "unavailable" && (
          <p className="mt-6 rounded-xl border border-line bg-muted p-4 text-[14px] text-ink-2">
            The calculator is unavailable: the PropIntel API is not reachable. Results are only ever produced by the
            backend finance engine, so none are shown.
          </p>
        )}
        {state === "invalid" && <p className="mt-6 rounded-xl border border-line bg-muted p-4 text-[14px] text-ink-2">{message}</p>}
        {state === "loading" && !result && <p className="mt-6 text-[14px] text-ink-3">Calculating…</p>}
        {result && state !== "unavailable" && (
          <>
            <dl className={`figures mt-4 grid grid-cols-2 gap-3 ${state === "invalid" ? "opacity-40" : ""}`}>
              {SHOWN.map((k) => {
                const f = result.results[k];
                if (!f) return null;
                return (
                  <div key={k} className="rounded-xl border border-line bg-surface p-3">
                    <dt className="text-[12px] text-ink-3">{f.label}</dt>
                    <dd className="mt-1 text-[20px] font-[600] text-ink">{format(k, f)}</dd>
                    {f.formula && <p className="mt-1 text-[11px] leading-snug text-ink-3">= {f.formula}</p>}
                  </div>
                );
              })}
            </dl>
            {result.warnings.length > 0 && (
              <ul className="mt-4 flex flex-col gap-1.5 text-[13px] text-sand-ink">
                {result.warnings.map((w) => (
                  <li key={w}>{w}</li>
                ))}
              </ul>
            )}
            <p className="mt-auto pt-4 text-[12px] leading-snug text-ink-3">
              {result.engine} · {result.disclaimer}
            </p>
          </>
        )}
      </div>
    </div>
  );
}
