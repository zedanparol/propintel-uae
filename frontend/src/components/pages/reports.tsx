"use client";

/* Reports: build a PDF investment analysis from a property and your assumptions. The backend
   gathers each figure from the tool that owns it and states anything missing; this page only
   collects inputs and shows the PDF. Prefilled from Property Valuation (?community=&type=&beds=
   &size=&price=) or an analyst run (?run=). */

import { useEffect, useRef, useState } from "react";

import { KindMarker, PageHeader, Panel } from "@/components/shell/ui";
import { generateReport } from "@/lib/valuation";

type Num = number | "";

interface Form {
  title: string;
  community: string;
  type: "" | "Unit" | "Villa";
  beds: Num;
  size: Num;
  price: Num;
  rent: Num;
  vacancy: Num;
  service: Num;
  maintenance: Num;
  management: Num;
  acquisition: Num;
  growth: Num;
  rentGrowth: Num;
  selling: Num;
  years: Num;
  loan: Num;
  rate: Num;
  term: Num;
  run: string;
}

const START: Form = {
  title: "",
  community: "",
  type: "Unit",
  beds: 1,
  size: 800,
  price: 1_200_000,
  rent: 80_000,
  vacancy: 5,
  service: 14_000,
  maintenance: 3_000,
  management: 5,
  acquisition: 50_000,
  growth: 0,
  rentGrowth: 0,
  selling: 2,
  years: 5,
  loan: 0,
  rate: 4.5,
  term: 25,
  run: "",
};

function NumField({ label, value, onChange, unit, step = 1, min = 0, max }: { label: string; value: Num; onChange: (v: Num) => void; unit?: string; step?: number; min?: number; max?: number }) {
  return (
    <label className="flex flex-col gap-1.5 text-[13px] text-ink-2">
      {label}
      <span className="flex items-center gap-2 rounded-xl border border-line bg-surface px-3 focus-within:border-accent">
        {unit === "AED" && <span className="text-ink-3">AED</span>}
        <input
          type="number"
          step={step}
          min={min}
          max={max}
          value={value}
          onChange={(e) => onChange(e.target.value === "" ? "" : e.target.valueAsNumber)}
          className="figures h-10 w-full bg-transparent text-[15px] text-accent outline-none"
        />
        {unit && unit !== "AED" && <span className="text-ink-3">{unit}</span>}
      </span>
    </label>
  );
}

export default function Reports() {
  const [f, setF] = useState<Form>(START);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pdf, setPdf] = useState<{ url: string; name: string } | null>(null);
  const urlRef = useRef<string | null>(null);
  const set = <K extends keyof Form>(k: K) => (v: Form[K]) => setF((x) => ({ ...x, [k]: v }));

  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    const num = (k: string) => (q.get(k) && Number.isFinite(Number(q.get(k))) ? Number(q.get(k)) : undefined);
    // eslint-disable-next-line react-hooks/set-state-in-effect -- prefill once from the link that opened the page
    setF((x) => ({
      ...x,
      community: q.get("community") ?? x.community,
      type: q.get("type") === "Villa" ? "Villa" : q.get("type") === "Unit" ? "Unit" : x.type,
      beds: num("beds") ?? x.beds,
      size: num("size") ?? x.size,
      price: num("price") ?? x.price,
      run: q.get("run") ?? x.run,
    }));
    return () => {
      if (urlRef.current) URL.revokeObjectURL(urlRef.current);
    };
  }, []);

  const v = (n: Num, scale = 1) => ({ value: (n === "" ? 0 : n) * scale });
  const submit = async () => {
    setBusy(true);
    setError(null);
    const out = await generateReport({
      property: {
        title: f.title || null,
        community: f.community || null,
        property_type: f.type || null,
        bedrooms: f.beds === "" ? null : f.beds,
        size_sqft: f.size === "" ? null : f.size,
      },
      investment: {
        purchase_price_aed: v(f.price),
        annual_rent_aed: v(f.rent),
        vacancy_rate: v(f.vacancy, 0.01),
        service_charges_aed: v(f.service),
        maintenance_aed: v(f.maintenance),
        management_fee_rate: v(f.management, 0.01),
        acquisition_costs_aed: v(f.acquisition),
        appreciation_rate: v(f.growth, 0.01),
        rent_growth_rate: v(f.rentGrowth, 0.01),
        selling_cost_rate: v(f.selling, 0.01),
        holding_years: f.years === "" ? 5 : f.years,
        financing: f.loan !== "" && f.loan > 0 ? { loan_amount_aed: f.loan, interest_rate_annual: (f.rate === "" ? 0 : f.rate) / 100, term_years: f.term === "" ? 25 : f.term } : null,
      },
      analysis_run_id: /^[0-9a-f-]{36}$/.test(f.run) ? f.run : null,
    });
    setBusy(false);
    if (!out.ok) {
      setError(out.message);
      return;
    }
    if (urlRef.current) URL.revokeObjectURL(urlRef.current);
    urlRef.current = URL.createObjectURL(out.blob);
    setPdf({ url: urlRef.current, name: out.filename });
  };

  return (
    <main className="mx-auto flex w-full max-w-[1400px] flex-col gap-6 px-[clamp(16px,3vw,40px)] py-8">
      <PageHeader
        title="Reports"
        description="A PDF investment analysis: summary, comparable sales, valuation, rents, yields, a scenario over the holding period, market trends, risks, sources and limitations. Sections without data say so."
      />
      <div className="grid items-start gap-6 xl:grid-cols-[440px_minmax(0,1fr)]">
        <form
          className="flex flex-col gap-6"
          onSubmit={(e) => {
            e.preventDefault();
            submit();
          }}
        >
          <Panel title="Property">
            <div className="grid grid-cols-2 gap-3">
              <label className="col-span-2 flex flex-col gap-1.5 text-[13px] text-ink-2">
                Report title (optional)
                <input value={f.title} maxLength={120} onChange={(e) => set("title")(e.target.value)} className="h-10 rounded-xl border border-line bg-surface px-3 text-[15px] text-ink outline-none focus:border-accent" />
              </label>
              <label className="col-span-2 flex flex-col gap-1.5 text-[13px] text-ink-2">
                Community (DLD area name)
                <input value={f.community} maxLength={160} placeholder="e.g. Dubai Marina" onChange={(e) => set("community")(e.target.value)} className="h-10 rounded-xl border border-line bg-surface px-3 text-[15px] text-ink outline-none focus:border-accent" />
              </label>
              <label className="flex flex-col gap-1.5 text-[13px] text-ink-2">
                Type
                <select value={f.type} onChange={(e) => set("type")(e.target.value as Form["type"])} className="h-10 rounded-xl border border-line bg-surface px-3 text-[15px] text-ink">
                  <option value="Unit">Apartment</option>
                  <option value="Villa">Villa or townhouse</option>
                </select>
              </label>
              <NumField label="Bedrooms (0 = studio)" value={f.beds} onChange={set("beds")} max={20} />
              <NumField label="Size" value={f.size} onChange={set("size")} unit="sq ft" step={10} />
            </div>
          </Panel>
          <Panel title="Your assumptions" right={<KindMarker kind="assumption" />}>
            <div className="grid grid-cols-2 gap-3">
              <NumField label="Purchase price" value={f.price} onChange={set("price")} unit="AED" step={10000} />
              <NumField label="Annual rent" value={f.rent} onChange={set("rent")} unit="AED" step={1000} />
              <NumField label="Vacancy" value={f.vacancy} onChange={set("vacancy")} unit="%" step={0.5} max={95} />
              <NumField label="Management fee" value={f.management} onChange={set("management")} unit="%" step={0.5} max={50} />
              <NumField label="Service charges / year" value={f.service} onChange={set("service")} unit="AED" step={500} />
              <NumField label="Maintenance / year" value={f.maintenance} onChange={set("maintenance")} unit="AED" step={500} />
              <NumField label="Acquisition costs" value={f.acquisition} onChange={set("acquisition")} unit="AED" step={1000} />
              <NumField label="Holding period" value={f.years} onChange={set("years")} unit="years" min={1} max={30} />
              <NumField label="Capital growth / year" value={f.growth} onChange={set("growth")} unit="%" step={0.5} min={-20} max={20} />
              <NumField label="Rent growth / year" value={f.rentGrowth} onChange={set("rentGrowth")} unit="%" step={0.5} min={-20} max={20} />
              <NumField label="Selling costs" value={f.selling} onChange={set("selling")} unit="%" step={0.5} max={20} />
              <NumField label="Loan amount (0 = cash)" value={f.loan} onChange={set("loan")} unit="AED" step={10000} />
              {f.loan !== "" && f.loan > 0 && (
                <>
                  <NumField label="Interest rate" value={f.rate} onChange={set("rate")} unit="%" step={0.05} max={30} />
                  <NumField label="Loan term" value={f.term} onChange={set("term")} unit="years" min={1} max={35} />
                </>
              )}
            </div>
            <p className="mt-3 text-[12px] leading-[1.5] text-ink-3">Capital growth defaults to 0%: growth is never assumed unless you set it.</p>
          </Panel>
          <Panel title="AI analyst run (optional)">
            <label className="flex flex-col gap-1.5 text-[13px] text-ink-2">
              Run id, from an analyst answer&apos;s link (?run=…)
              <input value={f.run} onChange={(e) => set("run")(e.target.value.trim())} placeholder="Leave empty to skip" className="figures h-10 rounded-xl border border-line bg-surface px-3 text-[14px] text-ink outline-none focus:border-accent" />
            </label>
          </Panel>
          <button
            type="submit"
            disabled={busy || f.price === "" || f.rent === ""}
            className="h-12 rounded-full bg-accent text-[15px] font-[560] text-white transition-transform duration-150 ease-[var(--ease-out)] active:scale-[0.97] disabled:opacity-40"
          >
            {busy ? "Building the report…" : "Generate PDF report"}
          </button>
          {error && (
            <p role="alert" className="rounded-xl border border-line bg-surface p-3 text-[14px] text-sand-ink">
              {error}
            </p>
          )}
        </form>

        <Panel
          title="Preview"
          right={
            pdf ? (
              <a href={pdf.url} download={pdf.name} className="inline-flex h-10 items-center rounded-full bg-accent px-4 text-[14px] font-[560] text-white">
                Download PDF
              </a>
            ) : undefined
          }
          className="xl:sticky xl:top-6"
        >
          {pdf ? (
            <iframe title="Report preview" src={pdf.url} className="h-[min(80dvh,900px)] w-full rounded-xl border border-line bg-muted" />
          ) : (
            <div className="flex h-[min(60dvh,640px)] items-center justify-center rounded-xl border border-dashed border-line bg-muted/50 p-6 text-center text-[14px] leading-[1.6] text-ink-3">
              The report appears here. It states the date it was generated, which figures are records, calculations, estimates or your
              assumptions, and that it is not a certified valuation.
            </div>
          )}
        </Panel>
      </div>
    </main>
  );
}
