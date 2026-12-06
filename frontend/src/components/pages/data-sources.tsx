"use client";

/* Data Sources: every source the platform knows, how it can be obtained, its licence, its checked
   status, and what this installation has actually imported (from GET /data/sources). Nothing is
   inferred: a source with no files says "Not imported". */

import { useEffect, useState } from "react";

import { Loading, PageHeader, Panel } from "@/components/shell/ui";
import { type Catalogue, type Source, getSources } from "@/lib/portfolio";

const whole = new Intl.NumberFormat("en-AE", { maximumFractionDigits: 0 });
const day = (iso: string | null) => (iso ? iso.slice(0, 10) : null);
const year = (iso: string | null) => (iso ? iso.slice(0, 4) : null);

const CATEGORY: Record<string, string> = {
  sales: "Sales",
  rents: "Rents",
  valuations: "Valuations",
  projects: "Projects",
  catalogue: "Catalogue",
  cpi: "Inflation",
  buildings: "Map data",
  places: "Places",
  boundaries: "Boundaries",
  roads: "Roads",
  heights: "Heights",
  macro: "Economy",
};

const REGISTER: Record<Source["status"], { label: string; shape: string; style: string }> = {
  available: { label: "Available", shape: "●", style: "text-ok-ink" },
  partial: { label: "Partly available", shape: "◐", style: "text-warn-ink" },
  unavailable: { label: "Not available", shape: "○", style: "text-risk" },
  not_checked: { label: "Not checked", shape: "◌", style: "text-ink-3" },
};

const LOCAL: Record<Source["local"]["state"], { label: string; style: string }> = {
  imported: { label: "Imported", style: "bg-accent-soft text-accent" },
  downloaded: { label: "Downloaded", style: "bg-muted text-ink-2" },
  not_imported: { label: "Not imported", style: "bg-[color-mix(in_oklab,var(--sand)_18%,white)] text-sand-ink" },
};

function SourceCard({ s }: { s: Source }) {
  const reg = REGISTER[s.status] ?? REGISTER.not_checked;
  const loc = LOCAL[s.local.state];
  const ok = s.local.imports.filter((r) => r.status === "succeeded");
  return (
    <li className="flex flex-col gap-3 rounded-2xl border border-line bg-surface p-4 shadow-[var(--shadow-1)]">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="text-[12px] text-ink-3">
            {s.publisher} · {CATEGORY[s.category] ?? s.category}
          </p>
          <h3 className="text-[16px] font-[620] leading-[1.35] text-ink">
            <a href={s.homepage_url} target="_blank" rel="noreferrer" className="hover:underline">
              {s.name}
            </a>
          </h3>
        </div>
        <span className={`shrink-0 rounded-full px-2.5 py-1 text-[12px] font-[620] ${loc.style}`}>{loc.label}</span>
      </div>

      <dl className="grid grid-cols-[110px_minmax(0,1fr)] gap-x-3 gap-y-1.5 text-[13px] leading-[1.5]">
        <dt className="text-ink-3">Status</dt>
        <dd className="text-ink-2">
          <span className={`mr-1 ${reg.style}`} aria-hidden>
            {reg.shape}
          </span>
          <span className="font-[560] text-ink">{reg.label}.</span> {s.status_detail}
        </dd>
        <dt className="text-ink-3">How to get it</dt>
        <dd className="text-ink-2">
          <span className="font-[560] text-ink">{s.access_label}.</span> {s.access_detail}
        </dd>
        <dt className="text-ink-3">Licence</dt>
        <dd className="text-ink-2">
          {s.licence_url ? (
            <a href={s.licence_url} target="_blank" rel="noreferrer" className="text-accent hover:underline">
              {s.licence_name}
            </a>
          ) : (
            (s.licence_name ?? "Not stated")
          )}
        </dd>
      </dl>

      {ok.length > 0 && (
        <div className="rounded-xl bg-muted/70 p-3 text-[13px]">
          <p className="mb-1.5 text-[12px] font-[600] text-ink-2">In this installation</p>
          <ul className="flex flex-col gap-1">
            {ok.map((r, i) => (
              <li key={i} className="figures flex flex-wrap justify-between gap-x-3 text-ink-2">
                <span className="text-ink">{r.dataset}</span>
                <span>
                  {r.stored_rows != null && <>{whole.format(r.stored_rows)} rows</>}
                  {r.period_start && r.period_end && (
                    <>
                      {" "}
                      · {year(r.period_start)} to {year(r.period_end)}
                    </>
                  )}
                  {r.finished_at && <> · imported {day(r.finished_at)}</>}
                  {r.is_demo && <> · Demo data</>}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {ok.length === 0 && s.local.raw_files.length > 0 && (
        <p className="rounded-xl bg-muted/70 p-3 text-[13px] text-ink-2">
          {s.local.raw_files.length} file{s.local.raw_files.length === 1 ? "" : "s"} downloaded
          {s.local.raw_files[0].retrieved_at && <> on {day(s.local.raw_files[0].retrieved_at)}</>}, used directly by the property map export rather than the import pipeline.
        </p>
      )}
      <p className="text-[12px] text-ink-3">Credit: {s.attribution}</p>
    </li>
  );
}

export default function DataSources() {
  const [cat, setCat] = useState<Catalogue | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getSources().then((r) => {
      if (r.status === "ok") setCat(r);
      else setError(r.message);
    });
  }, []);

  const groups: [string, Source[]][] = cat
    ? [
        ["Property records", cat.sources.filter((s) => ["sales", "rents", "valuations", "projects", "catalogue"].includes(s.category))],
        ["Economy and inflation", cat.sources.filter((s) => ["cpi", "macro"].includes(s.category))],
        ["Map", cat.sources.filter((s) => !["sales", "rents", "valuations", "projects", "catalogue", "cpi", "macro"].includes(s.category))],
      ]
    : [];

  return (
    <main className="mx-auto flex w-full max-w-[1400px] flex-col gap-6 px-[clamp(16px,3vw,40px)] py-8">
      <PageHeader
        title="Data sources"
        description="Where every figure can come from, how each source can legally be obtained, and what this installation has imported. Sources that are not imported stay empty: nothing is filled in with invented data."
      />

      {error && (
        <p role="alert" className="rounded-xl border border-line bg-surface p-4 text-[14px] text-sand-ink">
          {error} Start the API to see the source register.
        </p>
      )}
      {!cat && !error && <Loading label="Loading the source register" />}

      {cat && (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {[
              ["Sources registered", cat.summary.registered],
              ["Imported here", cat.summary.imported],
              ["Downloaded, used by the map", cat.summary.downloaded_only],
              ["Not imported yet", cat.summary.not_imported],
            ].map(([k, v]) => (
              <div key={k} className="rounded-2xl border border-line bg-surface px-4 py-3.5 shadow-[var(--shadow-1)]">
                <p className="figures text-[26px] font-[650] text-ink">{v}</p>
                <p className="text-[13px] text-ink-3">{k}</p>
              </div>
            ))}
          </div>

          <Panel title="Bring your own data">
            <div className="grid gap-4 text-[14px] leading-[1.6] text-ink-2 md:grid-cols-3">
              <div>
                <p className="font-[600] text-ink">1. Download</p>
                <p>
                  Export sales, rental contracts or valuations as CSV from the{" "}
                  <a href="https://dubailand.gov.ae/en/open-data/real-estate-data/" target="_blank" rel="noreferrer" className="text-accent hover:underline">
                    DLD open-data portal
                  </a>{" "}
                  or Dubai Data, under their terms. Downloads are manual: the portal is captcha-protected and is not scraped.
                </p>
              </div>
              <div>
                <p className="font-[600] text-ink">2. Import</p>
                <p>
                  Put the files in <code className="rounded bg-muted px-1 text-[13px]">data/inbox</code> and run{" "}
                  <code className="rounded bg-muted px-1 text-[13px]">propintel ingest-inbox</code>. Each file is checked, cleaned and stored with its checksum, row counts and a validation report.
                </p>
              </div>
              <div>
                <p className="font-[600] text-ink">3. Use</p>
                <p>Overview, Market Intelligence, the Explorer, valuations and reports switch from &ldquo;not imported&rdquo; to your records, each figure showing its source, period and sample size.</p>
              </div>
            </div>
          </Panel>

          {groups.map(([title, list]) =>
            list.length ? (
              <section key={title} aria-label={title} className="flex flex-col gap-3">
                <h2 className="text-[17px] font-[620] text-ink">{title}</h2>
                <ul className="grid gap-4 lg:grid-cols-2">
                  {list.map((s) => (
                    <SourceCard key={s.key} s={s} />
                  ))}
                </ul>
              </section>
            ) : null,
          )}
          <p className="text-[12px] leading-[1.55] text-ink-3">{cat.note}</p>
        </>
      )}
    </main>
  );
}
