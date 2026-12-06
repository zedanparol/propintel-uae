"use client";

/* Every figure the analyst used for one answer, in the order it was collected, with its kind,
   source, period, sample size and formula. Citations in the answer point here. */

import { useEffect, useRef } from "react";

import { type Analysis, formatValue } from "@/lib/analyst";

import { KIND_STYLE, KindPill } from "./kinds";

export default function EvidencePanel({ analysis, focus }: { analysis: Analysis | null; focus: string | null }) {
  const list = useRef<HTMLOListElement>(null);

  useEffect(() => {
    if (!focus || !list.current) return;
    const row = list.current.querySelector<HTMLElement>(`[data-evidence="${focus}"]`);
    row?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [focus]);

  if (!analysis) {
    return (
      <div className="glass glass-solid p-5 text-[14px] text-ink-2">
        <h2 className="text-[15px] font-[600] text-ink">Evidence</h2>
        <p className="mt-2 leading-[1.55]">
          Every figure in an answer cites its evidence, such as <span className="font-[600]">[E3]</span>. Ask a question and
          the records, calculations and assumptions behind the answer appear here.
        </p>
      </div>
    );
  }
  const kinds = Object.keys(KIND_STYLE) as (keyof typeof KIND_STYLE)[];
  const counts = kinds.map((k) => [k, analysis.evidence.filter((e) => e.kind === k).length] as const).filter(([, n]) => n);

  return (
    <div className="glass glass-solid flex max-h-full flex-col overflow-hidden">
      <div className="border-b border-line p-5 pb-4">
        <h2 className="text-[15px] font-[600] text-ink">Evidence ({analysis.evidence.length})</h2>
        <p className="mt-1 line-clamp-2 text-[12px] text-ink-3">For: {analysis.question}</p>
        {counts.length > 0 && (
          <ul className="mt-3 flex flex-wrap gap-1.5" aria-label="Evidence by kind">
            {counts.map(([k, n]) => (
              <li key={k} className="flex items-center gap-1.5 text-[12px] text-ink-2">
                <KindPill kind={k} /> {n}
              </li>
            ))}
          </ul>
        )}
      </div>
      {analysis.evidence.length === 0 ? (
        <p className="p-5 text-[13px] text-ink-2">No figures were used: the imported data could not answer this question.</p>
      ) : (
        <ol ref={list} className="figures flex flex-col gap-2 overflow-y-auto p-3">
          {analysis.evidence.map((e) => (
            <li
              key={e.id}
              data-evidence={e.id}
              className={`rounded-xl border p-3 text-[13px] transition-colors duration-300 ${focus === e.id ? "border-accent bg-accent-soft/60" : "border-line bg-surface"}`}
            >
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="text-[12px] font-[600] text-ink-3">
                    {e.id} <span className="ml-1">{<KindPill kind={e.kind} />}</span>
                  </p>
                  <p className="mt-1 font-[520] text-ink">{e.label}</p>
                </div>
                <p className="shrink-0 text-right text-[15px] font-[620] text-ink">{formatValue(e)}</p>
              </div>
              <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-[12px] text-ink-3">
                <dt>Source</dt>
                <dd className="text-ink-2">{e.source}</dd>
                {e.period && (
                  <>
                    <dt>Period</dt>
                    <dd className="text-ink-2">{e.period}</dd>
                  </>
                )}
                {e.sample_size != null && (
                  <>
                    <dt>Sample</dt>
                    <dd className="text-ink-2">{e.sample_size}</dd>
                  </>
                )}
                {e.formula && (
                  <>
                    <dt>Formula</dt>
                    <dd className="text-ink-2">{e.formula}</dd>
                  </>
                )}
                {e.note && (
                  <>
                    <dt>Note</dt>
                    <dd className="text-ink-2">{e.note}</dd>
                  </>
                )}
                {e.dataset_version && (
                  <>
                    <dt>Version</dt>
                    <dd className="break-all text-ink-2">{e.dataset_version}</dd>
                  </>
                )}
              </dl>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
