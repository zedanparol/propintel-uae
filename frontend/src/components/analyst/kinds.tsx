/* Evidence kinds and their colours, shared by citations and the evidence panel. */

import type { EvidenceKind } from "@/lib/analyst";

export const KIND_STYLE: Record<EvidenceKind, { chip: string; dot: string; short: string }> = {
  record: { chip: "bg-accent-soft text-accent", dot: "bg-accent", short: "Record" },
  calculated: { chip: "bg-[#E9ECF0] text-[#3E4756]", dot: "bg-[#6B7585]", short: "Calculated" },
  estimate: { chip: "bg-[#DDEDEA] text-[#2F6B62]", dot: "bg-[#3F8A7E]", short: "Estimate" },
  assumption: {
    chip: "bg-[color-mix(in_oklab,var(--sand)_22%,white)] text-sand-ink",
    dot: "bg-[var(--sand)]",
    short: "Assumption",
  },
  interpretation: { chip: "bg-[#EEE8F5] text-[#5B4A7A]", dot: "bg-[#7E6AA3]", short: "Interpretation" },
};

export function KindPill({ kind }: { kind: EvidenceKind }) {
  const k = KIND_STYLE[kind] ?? KIND_STYLE.calculated;
  return <span className={`inline-block rounded-full px-2 py-0.5 text-[11px] font-[600] ${k.chip}`}>{k.short}</span>;
}
