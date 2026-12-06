"use client";

/* The community ledger: every community the API returned (or the Demo set), sortable, with the
   period, sample size and source on every row's context. */

import { useMemo, useState } from "react";

import { type CommunityData, aed } from "@/lib/communities";

type SortKey = "name" | "ppsf" | "price" | "sales";

const COLUMNS: { key: SortKey; label: string; numeric: boolean }[] = [
  { key: "name", label: "Community", numeric: false },
  { key: "ppsf", label: "Median AED per sq ft", numeric: true },
  { key: "price", label: "Median price (AED)", numeric: true },
  { key: "sales", label: "Sales (sample size)", numeric: true },
];

export default function MarketLedger({ data }: { data: CommunityData }) {
  const [sort, setSort] = useState<SortKey>("ppsf");
  const [desc, setDesc] = useState(true);
  const rows = useMemo(() => {
    const value = (c: CommunityData["communities"][number]) =>
      sort === "name" ? c.name : sort === "ppsf" ? (c.medianPpsf ?? -1) : sort === "price" ? (c.medianPrice ?? -1) : c.sales;
    return [...data.communities].sort((a, b) => {
      const x = value(a);
      const y = value(b);
      const r = typeof x === "string" ? x.localeCompare(y as string) : (x as number) - (y as number);
      return desc ? -r : r;
    });
  }, [data, sort, desc]);
  const max = Math.max(...data.communities.map((c) => c.medianPpsf ?? 0), 1);

  const pick = (k: SortKey) => {
    if (k === sort) setDesc((d) => !d);
    else {
      setSort(k);
      setDesc(k !== "name");
    }
  };

  return (
    <div className="glass overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-4">
        <p className="text-[14px] text-ink-2">
          {data.isDemo ? (
            <>
              <span className="mr-2 rounded-full bg-[color-mix(in_oklab,var(--sand)_22%,white)] px-2 py-0.5 text-[12px] font-[620] text-sand-ink">Demo data</span>
              Sample figures, not DLD records. The ledger switches to registered sales once they are imported.
            </>
          ) : (
            <>
              {data.source} · {data.period} · market sales only, flagged records excluded
            </>
          )}
        </p>
        <p className="text-[13px] text-ink-3">{rows.length} communities</p>
      </div>
      <div className="max-h-[560px] overflow-auto">
        <table className="figures w-full text-[14px]">
          <caption className="sr-only">Communities by median price per square foot</caption>
          <thead className="sticky top-0 z-10 bg-muted text-[12px] text-ink-2">
            <tr>
              {COLUMNS.map((c) => (
                <th
                  key={c.key}
                  scope="col"
                  aria-sort={sort === c.key ? (desc ? "descending" : "ascending") : "none"}
                  className={`px-5 py-2.5 font-[560] ${c.numeric ? "text-right" : "text-left"} ${c.key === "price" ? "max-sm:hidden" : ""}`}
                >
                  <button onClick={() => pick(c.key)} className="inline-flex items-center gap-1 hover:text-ink">
                    {c.label}
                    <span aria-hidden className={sort === c.key ? "text-accent" : "opacity-0"}>
                      {desc ? "↓" : "↑"}
                    </span>
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((c) => (
              <tr key={c.name} className="border-t border-line hover:bg-[color-mix(in_oklab,var(--muted)_60%,white)]">
                <th scope="row" className="wdth-condensed px-5 py-2.5 text-left font-[520] text-ink">
                  {c.name}
                </th>
                <td className="px-5 py-2.5 text-right">
                  <span className="inline-flex items-center gap-3">
                    <span aria-hidden className="hidden h-1.5 w-24 overflow-hidden rounded-full bg-muted sm:inline-block">
                      <span className="block h-full rounded-full bg-accent/70" style={{ width: `${((c.medianPpsf ?? 0) / max) * 100}%` }} />
                    </span>
                    {c.medianPpsf != null ? aed.format(c.medianPpsf) : "Too few sales"}
                  </span>
                </td>
                <td className="px-5 py-2.5 text-right max-sm:hidden">{c.medianPrice != null ? aed.format(c.medianPrice) : "—"}</td>
                <td className="px-5 py-2.5 text-right text-ink-2">{aed.format(c.sales)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
