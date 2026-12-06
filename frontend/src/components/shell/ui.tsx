"use client";

/* Small shared pieces for the app pages: page header, evidence-kind marker (shape + label, never
   colour alone: design plan 7), Demo data chip, panels, and the honest empty states. */

import { type ReactNode, useCallback, useEffect, useState } from "react";

import type { Kind } from "@/lib/market";

export function PageHeader({ title, description, right }: { title: string; description: ReactNode; right?: ReactNode }) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-4 border-b border-line pb-5">
      <div className="max-w-[46rem]">
        <h1 className="wdth-heading text-[clamp(26px,2.6vw,34px)] font-[620] leading-[1.1] tracking-[-0.01em] text-ink">{title}</h1>
        <p className="mt-2 text-[15px] leading-[1.55] text-ink-2">{description}</p>
      </div>
      {right && <div className="flex flex-wrap items-center gap-2">{right}</div>}
    </header>
  );
}

const KIND_LABEL: Record<Kind, string> = {
  record: "Record",
  estimate: "Estimate",
  calculated: "Calculated",
  assumption: "Your assumption",
  interpretation: "Interpretation",
};

function KindShape({ kind }: { kind: Kind }) {
  const c = "currentColor";
  switch (kind) {
    case "record":
      return <rect x="2" y="2" width="8" height="8" rx="1" fill={c} />;
    case "estimate":
      return <circle cx="6" cy="6" r="4" fill="none" stroke={c} strokeWidth="1.5" />;
    case "calculated":
      return (
        <g stroke={c} strokeWidth="1.6" strokeLinecap="round">
          <path d="M2.5 4.5h7M2.5 7.5h7" />
        </g>
      );
    case "assumption":
      return <rect x="2" y="2" width="8" height="8" rx="1" fill="none" stroke={c} strokeWidth="1.3" strokeDasharray="2 1.5" />;
    default:
      return <text x="2" y="10" fontSize="10" fill={c}>&ldquo;</text>;
  }
}

export function KindMarker({ kind }: { kind: Kind }) {
  return (
    <span className="inline-flex items-center gap-1.5 text-[12px] text-ink-2">
      <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden className={kind === "assumption" ? "text-accent" : "text-ink-2"}>
        <KindShape kind={kind} />
      </svg>
      {KIND_LABEL[kind]}
    </span>
  );
}

export function DemoChip({ children = "Demo data" }: { children?: ReactNode }) {
  return (
    <span className="inline-flex items-center rounded-full border border-[color-mix(in_oklab,var(--sand)_55%,white)] bg-[color-mix(in_oklab,var(--sand)_18%,white)] px-2.5 py-1 text-[12px] font-[620] text-sand-ink">
      {children}
    </span>
  );
}

export function Panel({ title, children, right, className = "" }: { title?: string; children: ReactNode; right?: ReactNode; className?: string }) {
  return (
    <section className={`rounded-2xl border border-line bg-surface p-5 shadow-[var(--shadow-1)] ${className}`}>
      {(title || right) && (
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          {title && <h2 className="text-[15px] font-[600] text-ink">{title}</h2>}
          {right}
        </div>
      )}
      {children}
    </section>
  );
}

/** ?demo=1 in the URL turns on Demo data for market pages, so it is explicit and shareable. */
export function useDemo(): [boolean, (on: boolean) => void] {
  const [demo, setDemoState] = useState(false);
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- read the URL once after hydration
    setDemoState(new URLSearchParams(window.location.search).get("demo") === "1");
  }, []);
  const setDemo = useCallback((on: boolean) => {
    const url = new URL(window.location.href);
    if (on) url.searchParams.set("demo", "1");
    else url.searchParams.delete("demo");
    history.replaceState(null, "", url);
    setDemoState(on);
  }, []);
  return [demo, setDemo];
}

export function DemoBanner({ onExit }: { onExit: () => void }) {
  return (
    <div role="note" className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[color-mix(in_oklab,var(--sand)_55%,white)] bg-[color-mix(in_oklab,var(--sand)_12%,white)] px-4 py-3 text-[14px] text-sand-ink">
      <p>
        <span className="font-[650]">Demo data.</span> Made-up figures to preview this page. They are not DLD records and must not be used for
        decisions.
      </p>
      <button type="button" onClick={onExit} className="rounded-full px-3 py-1.5 font-[560] text-accent hover:bg-surface">
        Show real data only
      </button>
    </div>
  );
}

export function Unavailable({
  status,
  message,
  what,
  onDemo,
}: {
  status: "unavailable" | "unreachable";
  message: string;
  what: string;
  onDemo?: () => void;
}) {
  return (
    <section className="rounded-2xl border border-line bg-surface p-6 shadow-[var(--shadow-1)]">
      <p className="text-[12px] font-[650] uppercase tracking-[0.08em] text-sand-ink">{status === "unreachable" ? "API not reachable" : "No data yet"}</p>
      <h2 className="mt-2 text-[20px] font-[620] text-ink">{what}</h2>
      <p className="mt-2 max-w-[44rem] text-[14px] leading-[1.6] text-ink-2">{message}</p>
      {status === "unavailable" && (
        <ol className="mt-4 max-w-[44rem] list-decimal pl-5 text-[14px] leading-[1.7] text-ink-2">
          <li>Download the DLD Transactions and Rental contracts files from Dubai Data.</li>
          <li>
            Put them in <code className="rounded bg-muted px-1">data/inbox</code>.
          </li>
          <li>
            Run <code className="rounded bg-muted px-1">python -m app.cli ingest-inbox</code> in the backend. The figures appear here, each with
            its source and period.
          </li>
        </ol>
      )}
      {onDemo && (
        <button
          type="button"
          onClick={onDemo}
          className="mt-5 inline-flex h-10 items-center rounded-full border border-line bg-surface px-4 text-[14px] font-[560] text-accent transition-transform duration-150 ease-[var(--ease-out)] hover:bg-muted active:scale-[0.97]"
        >
          Preview with Demo data
        </button>
      )}
    </section>
  );
}

export function Loading({ label = "Loading" }: { label?: string }) {
  return (
    <div role="status" className="rounded-2xl border border-line bg-surface p-6 text-[14px] text-ink-3">
      <span className="inline-block h-2 w-2 animate-pulse rounded-full bg-accent align-middle motion-reduce:animate-none" /> {label}…
    </div>
  );
}
