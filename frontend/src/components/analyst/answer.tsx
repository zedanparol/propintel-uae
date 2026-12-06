"use client";

/* One analyst answer: status, the answer with clickable evidence citations, limitations,
   conflicts, removed sentences, and the run's real trace. */

import Link from "next/link";
import { Fragment, type ReactNode, useState } from "react";

import { type Analysis, type Evidence, STEP_LABEL, formatValue } from "@/lib/analyst";

import { KIND_STYLE } from "./kinds";

const STATUS: Record<string, { label: string; style: string }> = {
  answered: { label: "Answered from the data", style: "bg-accent-soft text-accent" },
  insufficient_data: {
    label: "Not enough data",
    style: "bg-[color-mix(in_oklab,var(--sand)_22%,white)] text-sand-ink",
  },
  unsupported: { label: "Outside what the analyst covers", style: "bg-muted text-ink-2" },
};

function Cited({ text, byId, onCite }: { text: string; byId: Map<string, Evidence>; onCite: (id: string) => void }) {
  const parts = text.split(/\[(E\d+)\]/g);
  return (
    <>
      {parts.map((p, i) => {
        if (i % 2 === 0) return <Fragment key={i}>{p}</Fragment>;
        const e = byId.get(p);
        const k = e ? KIND_STYLE[e.kind] : null;
        return (
          <button
            key={i}
            type="button"
            onClick={() => onCite(p)}
            title={e ? `${e.label}: ${formatValue(e)} (${e.kind_label})` : p}
            aria-label={e ? `Evidence ${p}: ${e.label}, ${formatValue(e)}` : `Evidence ${p}`}
            className={`mx-0.5 inline-flex translate-y-[-1px] items-center rounded-md px-1.5 py-0 align-middle text-[11px] font-[650] transition-transform duration-150 active:scale-[0.96] ${k?.chip ?? "bg-muted text-ink-2"}`}
          >
            {p}
          </button>
        );
      })}
    </>
  );
}

function Section({ title, tone, children }: { title: string; tone?: "warn"; children: ReactNode }) {
  return (
    <div
      className={`mt-4 rounded-xl border p-3.5 text-[13px] leading-[1.55] ${tone === "warn" ? "border-[color-mix(in_oklab,var(--sand)_55%,white)] bg-[color-mix(in_oklab,var(--sand)_10%,white)]" : "border-line bg-surface"}`}
    >
      <p className={`text-[12px] font-[650] ${tone === "warn" ? "text-sand-ink" : "text-ink-2"}`}>{title}</p>
      <div className="mt-1.5 text-ink-2">{children}</div>
    </div>
  );
}

export default function Answer({ analysis, onCite }: { analysis: Analysis; onCite: (id: string) => void }) {
  const [trace, setTrace] = useState(false);
  const byId = new Map(analysis.evidence.map((e) => [e.id, e]));
  const status = STATUS[analysis.status] ?? { label: analysis.status, style: "bg-muted text-ink-2" };
  const total = analysis.how_it_was_reached.reduce((s, t) => s + (t.duration_ms || 0), 0);
  const details = analysis.findings.flatMap((f) => f.details.map((d) => ({ agent: f.agent, d })));

  return (
    <article className="glass glass-solid p-5" aria-label="Analyst answer">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className={`rounded-full px-2.5 py-1 text-[12px] font-[600] ${status.style}`}>{status.label}</span>
        <span className="text-[12px] text-ink-3">
          {analysis.evidence.length} figures cited · {Math.round(total)} ms
        </span>
      </div>

      <div className="mt-3 flex flex-col gap-2 text-[16px] leading-[1.6] text-ink">
        {analysis.answer.map((s, i) => (
          <p key={i}>
            <Cited text={s} byId={byId} onCite={onCite} />
          </p>
        ))}
      </div>

      {details.length > 0 && (
        <ul className="mt-3 flex flex-col gap-1.5 text-[14px] leading-[1.55] text-ink-2">
          {details.map(({ agent, d }, i) => (
            <li key={i} className="flex gap-2">
              <span aria-hidden className="mt-[9px] h-1 w-1 shrink-0 rounded-full bg-ink-3" />
              <span>
                <Cited text={d} byId={byId} onCite={onCite} />
                <span className="ml-1.5 text-[12px] text-ink-3">({agent})</span>
              </span>
            </li>
          ))}
        </ul>
      )}

      {analysis.criteria.length > 0 && (
        <Section title="Your criteria">
          <ul className="list-disc pl-4">
            {analysis.criteria.map((c, i) => (
              <li key={i}>
                <Cited text={c} byId={byId} onCite={onCite} />
              </li>
            ))}
          </ul>
        </Section>
      )}
      {analysis.conflicts.length > 0 && (
        <Section title="Conflicts between specialists" tone="warn">
          <ul className="list-disc pl-4">
            {analysis.conflicts.map((c, i) => (
              <li key={i}>
                <Cited text={c} byId={byId} onCite={onCite} />
              </li>
            ))}
          </ul>
        </Section>
      )}
      {analysis.limitations.length > 0 && (
        <Section title="Limitations" tone="warn">
          <ul className="list-disc pl-4">
            {analysis.limitations.map((l, i) => (
              <li key={i}>{l}</li>
            ))}
          </ul>
        </Section>
      )}
      {analysis.removed_unsupported_sentences.length > 0 && (
        <Section title="Removed by the number check">
          {analysis.removed_unsupported_sentences.length} sentence
          {analysis.removed_unsupported_sentences.length === 1 ? " was" : "s were"} removed because their numbers could not be
          traced to a tool result.
        </Section>
      )}

      <div className="mt-4 border-t border-line pt-3">
        <button
          type="button"
          aria-expanded={trace}
          onClick={() => setTrace((t) => !t)}
          className="text-[13px] font-[560] text-accent hover:underline"
        >
          {trace ? "Hide how it was reached" : "How it was reached"}
        </button>
        {trace && (
          <ol className="figures mt-2 flex flex-col gap-1 text-[13px]">
            {analysis.how_it_was_reached.map((t, i) => (
              <li key={i} className="grid grid-cols-[20px_1fr_auto_auto] items-center gap-3 rounded-lg px-2 py-1 odd:bg-muted/60">
                <span className="text-ink-3">{i + 1}</span>
                <span className="text-ink">{STEP_LABEL[t.node] ?? t.node}</span>
                <span
                  className={`text-[12px] ${t.status === "done" ? "text-ink-2" : t.status === "skipped" ? "text-ink-3" : "text-sand-ink"}`}
                >
                  {t.status === "done" ? "Done" : t.status === "skipped" ? "Not needed" : t.status.replace("_", " ")}
                </span>
                <span className="w-16 text-right text-[12px] text-ink-3">{Math.round(t.duration_ms)} ms</span>
              </li>
            ))}
          </ol>
        )}
        <p className="mt-3 text-[11px] leading-[1.5] text-ink-3">
          {analysis.llm.provider === "offline"
            ? "Written by rules and templates (no language model). "
            : `Model: ${analysis.llm.model}, ${analysis.llm.calls} calls, US$${analysis.llm.cost_usd.toFixed(4)}. `}
          {analysis.disclaimer}
        </p>
        {analysis.status === "answered" && (
          <Link href={`/reports?run=${analysis.run_id}`} className="mt-2 inline-block text-[13px] font-[560] text-accent hover:underline">
            Add this answer to a PDF report
          </Link>
        )}
      </div>
    </article>
  );
}
