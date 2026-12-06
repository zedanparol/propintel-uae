"use client";

/* Investment Explorer (design plan 6): filters, community results, an inspector and a
   comparison tray of up to three. Results are communities supported by registered sales (and
   rents for yields), never individual listings. Yields are calculated, medians are records. */

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import { DemoBanner, DemoChip, KindMarker, Loading, PageHeader, Panel, Unavailable, useDemo } from "@/components/shell/ui";
import { demoCommunities } from "@/lib/demo-market";
import { type CommunityRow, type Communities, type Unavailable as U, aedCompact, getCommunities } from "@/lib/market";

type SortKey = "sales" | "gross_yield_pct" | "median_price_aed" | "median_price_per_sqft";
const whole = new Intl.NumberFormat("en-AE", { maximumFractionDigits: 0 });
const two = new Intl.NumberFormat("en-AE", { maximumFractionDigits: 2 });
const MAX_COMPARE = 3;

const COLUMNS: { key: SortKey; label: string }[] = [
  { key: "median_price_aed", label: "Median price" },
  { key: "median_price_per_sqft", label: "AED / sq ft" },
  { key: "gross_yield_pct", label: "Gross yield" },
  { key: "sales", label: "Sales" },
];

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="flex flex-col gap-1.5 text-[13px] text-ink-2">
      {label}
      {children}
    </label>
  );
}

function Inspector({
  row,
  data,
  onCompare,
  comparing,
}: {
  row: CommunityRow;
  data: Communities;
  onCompare: () => void;
  comparing: boolean;
}) {
  const q = `How has ${row.community} performed over the last 3 years, and what yield do flats get?`;
  return (
    <Panel title={row.community} right={data.demo ? <DemoChip /> : undefined}>
      <dl className="figures grid grid-cols-[1fr_auto] gap-x-4 gap-y-2.5 text-[14px]">
        <dt className="text-ink-2">
          Median sale price <KindMarker kind="record" />
        </dt>
        <dd className="text-right font-[600]">
          {row.median_price_aed != null ? `AED ${whole.format(row.median_price_aed)}` : "Too few sales"}
        </dd>
        <dt className="text-ink-2">
          Median price per sq ft <KindMarker kind="record" />
        </dt>
        <dd className="text-right font-[600]">
          {row.median_price_per_sqft != null ? `AED ${whole.format(row.median_price_per_sqft)}` : "—"}
        </dd>
        <dt className="text-ink-2">
          Gross rental yield <KindMarker kind="calculated" />
        </dt>
        <dd className="text-right font-[600]">
          {row.gross_yield_pct != null ? `${two.format(row.gross_yield_pct)}%` : "Not enough rents"}
        </dd>
        <dt className="text-ink-2">Sales (sample)</dt>
        <dd className="text-right">{whole.format(row.sales)}</dd>
        <dt className="text-ink-2">Rental contracts</dt>
        <dd className="text-right">{row.rent_contracts != null ? whole.format(row.rent_contracts) : "Not imported"}</dd>
      </dl>
      <p className="mt-3 text-[12px] leading-[1.5] text-ink-3">
        {data.demo ? "Demo data, not DLD records. " : `${data.source}, ${row.period.start} to ${row.period.end}. `}
        {row.gross_yield_pct != null &&
          `Yield: ${data.yield.formula}; ${row.yield_segments} segment${row.yield_segments === 1 ? "" : "s"}.`}
        {row.note && ` ${row.note}`}
      </p>
      <div className="mt-4 flex flex-wrap gap-2">
        <button
          type="button"
          onClick={onCompare}
          className="h-10 rounded-full border border-line bg-surface px-4 text-[14px] font-[560] text-accent transition-transform duration-150 ease-[var(--ease-out)] hover:bg-muted active:scale-[0.97]"
        >
          {comparing ? "Remove from comparison" : "Add to comparison"}
        </button>
        <Link
          href={`/analyst?q=${encodeURIComponent(q)}`}
          className="inline-flex h-10 items-center rounded-full bg-accent px-4 text-[14px] font-[560] text-white transition-transform duration-150 ease-[var(--ease-out)] active:scale-[0.97]"
        >
          Ask the analyst
        </Link>
      </div>
    </Panel>
  );
}

export default function InvestmentExplorer() {
  const [demo, setDemo] = useDemo();
  const [data, setData] = useState<Communities | U | null>(null);
  const [budget, setBudget] = useState<number | "">("");
  const [minYield, setMinYield] = useState<number | "">("");
  const [minSales, setMinSales] = useState(0);
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<SortKey>("sales");
  const [desc, setDesc] = useState(true);
  const [selected, setSelected] = useState<string | null>(null);
  const [compare, setCompare] = useState<string[]>([]);

  useEffect(() => {
    let live = true;
    if (demo) {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- demo data is synchronous
      setData(demoCommunities());
      return;
    }
    setData(null);
    getCommunities(12, 300).then((d) => live && setData(d));
    return () => {
      live = false;
    };
  }, [demo]);

  const rows = useMemo(() => {
    if (!data || data.status !== "ok") return [];
    const q = query.trim().toLowerCase();
    return data.communities
      .filter((c) => (budget === "" ? true : c.median_price_aed != null && c.median_price_aed <= budget))
      .filter((c) => (minYield === "" ? true : c.gross_yield_pct != null && c.gross_yield_pct >= minYield))
      .filter((c) => c.sales >= minSales)
      .filter((c) => !q || c.community.toLowerCase().includes(q))
      .sort((a, b) => {
        const x = a[sort] ?? -Infinity;
        const y = b[sort] ?? -Infinity;
        return desc ? (y as number) - (x as number) : (x as number) - (y as number);
      });
  }, [data, budget, minYield, minSales, query, sort, desc]);

  const ok = data?.status === "ok" ? data : null;
  const byName = new Map(ok?.communities.map((c) => [c.community, c]) ?? []);
  const current = selected ? byName.get(selected) : rows[0];
  const toggleCompare = (name: string) =>
    setCompare((c) => (c.includes(name) ? c.filter((x) => x !== name) : c.length < MAX_COMPARE ? [...c, name] : c));

  return (
    <main className="mx-auto flex w-full max-w-[1400px] flex-col gap-6 px-[clamp(16px,3vw,40px)] py-8 pb-28">
      <PageHeader
        title="Investment Explorer"
        description="Find communities that fit a budget and a yield target. Results are communities backed by registered sales and rents, never individual listings."
        right={ok?.demo ? <DemoChip /> : undefined}
      />
      {demo && <DemoBanner onExit={() => setDemo(false)} />}
      {!data ? (
        <Loading label="Loading communities" />
      ) : data.status !== "ok" ? (
        <Unavailable
          status={data.status}
          message={data.message}
          what="The explorer needs the DLD sales and rents files"
          onDemo={data.status === "unavailable" ? () => setDemo(true) : undefined}
        />
      ) : (
        <div className="grid items-start gap-6 lg:grid-cols-[320px_minmax(0,1fr)]">
          <div className="flex flex-col gap-6">
            <Panel title="Filters" className="h-fit">
              <div className="flex flex-col gap-4">
                <Field label="Community">
                  <input
                    type="search"
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    placeholder="Search…"
                    className="h-10 rounded-xl border border-line bg-surface px-3 text-[15px] text-ink outline-none focus:border-accent"
                  />
                </Field>
                <Field label="Budget (median price up to)">
                  <span className="flex items-center gap-2 rounded-xl border border-line bg-surface px-3 focus-within:border-accent">
                    <span className="text-ink-3">AED</span>
                    <input
                      type="number"
                      min={0}
                      step={50000}
                      value={budget}
                      placeholder="Any"
                      onChange={(e) => setBudget(e.target.value === "" ? "" : e.target.valueAsNumber)}
                      className="figures h-10 w-full bg-transparent text-[15px] text-accent outline-none"
                    />
                  </span>
                </Field>
                <Field label="Minimum gross yield">
                  <span className="flex items-center gap-2 rounded-xl border border-line bg-surface px-3 focus-within:border-accent">
                    <input
                      type="number"
                      min={0}
                      max={20}
                      step={0.5}
                      value={minYield}
                      placeholder="Any"
                      onChange={(e) => setMinYield(e.target.value === "" ? "" : e.target.valueAsNumber)}
                      className="figures h-10 w-full bg-transparent text-[15px] text-accent outline-none"
                    />
                    <span className="text-ink-3">%</span>
                  </span>
                </Field>
                <Field label={`At least ${minSales} sales`}>
                  <input
                    type="range"
                    min={0}
                    max={500}
                    step={10}
                    value={minSales}
                    onChange={(e) => setMinSales(e.target.valueAsNumber)}
                    className="accent-[var(--accent)]"
                  />
                </Field>
                <p className="text-[12px] leading-[1.5] text-ink-3">
                  <KindMarker kind="assumption" /> Filters are your choices. Period: {ok!.period.start} to {ok!.period.end}.
                  {ok!.rents_status !== "ok" && " Rents are not imported, so yields are not available."}
                </p>
              </div>
            </Panel>
            {current ? (
              <Inspector
                row={current}
                data={ok!}
                comparing={compare.includes(current.community)}
                onCompare={() => toggleCompare(current.community)}
              />
            ) : (
              <Panel>
                <p className="text-[14px] text-ink-2">Select a community to see its figures.</p>
              </Panel>
            )}
          </div>

          <Panel
            title={`${rows.length} communities`}
            right={<p className="text-[12px] text-ink-3">Map view needs community boundaries, not imported yet.</p>}
          >
            <div className="max-h-[640px] overflow-auto">
              <table className="figures w-full min-w-[560px] text-[14px]">
                <thead className="sticky top-0 z-10 bg-surface text-left text-[12px] text-ink-3">
                  <tr className="border-b border-line">
                    <th className="py-2 pr-3 font-[500]">Community</th>
                    {COLUMNS.map((c) => (
                      <th
                        key={c.key}
                        className="py-2 pr-3 text-right font-[500]"
                        aria-sort={sort === c.key ? (desc ? "descending" : "ascending") : "none"}
                      >
                        <button
                          type="button"
                          onClick={() => (sort === c.key ? setDesc((d) => !d) : (setSort(c.key), setDesc(true)))}
                          className="inline-flex items-center gap-1 hover:text-ink"
                        >
                          {c.label}
                          <span aria-hidden className={sort === c.key ? "text-accent" : "opacity-0"}>
                            {desc ? "↓" : "↑"}
                          </span>
                        </button>
                      </th>
                    ))}
                    <th className="py-2 font-[500]">
                      <span className="sr-only">Compare</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((c) => {
                    const active = current?.community === c.community;
                    return (
                      <tr
                        key={c.community}
                        className={`border-b border-line last:border-0 ${active ? "bg-accent-soft/50" : "hover:bg-muted/60"}`}
                      >
                        <th scope="row" className="py-2.5 pr-3 text-left font-[520]">
                          <button
                            type="button"
                            onClick={() => setSelected(c.community)}
                            className="wdth-condensed text-left hover:text-accent"
                            aria-pressed={active}
                          >
                            {c.community}
                          </button>
                        </th>
                        <td className="py-2.5 pr-3 text-right">{c.median_price_aed != null ? aedCompact(c.median_price_aed) : "—"}</td>
                        <td className="py-2.5 pr-3 text-right">
                          {c.median_price_per_sqft != null ? whole.format(c.median_price_per_sqft) : "—"}
                        </td>
                        <td className="py-2.5 pr-3 text-right">{c.gross_yield_pct != null ? `${two.format(c.gross_yield_pct)}%` : "—"}</td>
                        <td className="py-2.5 pr-3 text-right text-ink-2">{whole.format(c.sales)}</td>
                        <td className="py-2.5 text-right">
                          <input
                            type="checkbox"
                            aria-label={`Compare ${c.community}`}
                            checked={compare.includes(c.community)}
                            disabled={!compare.includes(c.community) && compare.length >= MAX_COMPARE}
                            onChange={() => toggleCompare(c.community)}
                            className="h-4 w-4 accent-[var(--accent)]"
                          />
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              {rows.length === 0 && <p className="py-6 text-center text-[14px] text-ink-3">No community matches these filters.</p>}
            </div>
          </Panel>
        </div>
      )}

      {ok && compare.length > 0 && (
        <section
          aria-label="Comparison"
          className="fixed inset-x-0 bottom-0 z-30 border-t border-line bg-[color-mix(in_oklab,var(--bg)_92%,transparent)] px-[clamp(16px,3vw,40px)] pb-[calc(env(safe-area-inset-bottom)+12px)] pt-3 backdrop-blur-md lg:left-[248px]"
        >
          <div className="mx-auto max-w-[1400px] overflow-x-auto">
            <table className="figures w-full min-w-[520px] text-[13px]">
              <thead className="text-left text-[12px] text-ink-3">
                <tr>
                  <th className="py-1 pr-3 font-[500]">
                    Comparison ({compare.length} of {MAX_COMPARE})
                  </th>
                  {COLUMNS.map((c) => (
                    <th key={c.key} className="py-1 pr-3 text-right font-[500]">
                      {c.label}
                    </th>
                  ))}
                  <th />
                </tr>
              </thead>
              <tbody>
                {compare.map((name) => {
                  const c = byName.get(name)!;
                  return (
                    <tr key={name} className="border-t border-line">
                      <th scope="row" className="py-1.5 pr-3 text-left font-[560] text-ink">
                        {name}
                      </th>
                      <td className="py-1.5 pr-3 text-right">{c.median_price_aed != null ? aedCompact(c.median_price_aed) : "—"}</td>
                      <td className="py-1.5 pr-3 text-right">
                        {c.median_price_per_sqft != null ? whole.format(c.median_price_per_sqft) : "—"}
                      </td>
                      <td className="py-1.5 pr-3 text-right">{c.gross_yield_pct != null ? `${two.format(c.gross_yield_pct)}%` : "—"}</td>
                      <td className="py-1.5 pr-3 text-right">{whole.format(c.sales)}</td>
                      <td className="py-1.5 text-right">
                        <button
                          type="button"
                          aria-label={`Remove ${name}`}
                          onClick={() => toggleCompare(name)}
                          className="h-7 w-7 rounded-full text-ink-3 hover:bg-muted"
                        >
                          ×
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            {ok.demo && <p className="mt-1 text-[11px] font-[600] text-sand-ink">Demo data</p>}
          </div>
        </section>
      )}
    </main>
  );
}
