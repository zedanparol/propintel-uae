/* Shared section frame for the landing page: an eyebrow, a heading and a short lede. */

import type { ReactNode } from "react";

export default function Section({
  id,
  eyebrow,
  title,
  lede,
  children,
}: {
  id: string;
  eyebrow: string;
  title: string;
  lede?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section id={id} aria-labelledby={`${id}-title`} className="scroll-mt-24 px-[clamp(20px,5vw,72px)] py-[clamp(64px,9vw,120px)]">
      <div className="mx-auto max-w-[1240px]">
        <p className="text-[13px] font-[560] uppercase tracking-[0.08em] text-sand-ink">{eyebrow}</p>
        <h2 id={`${id}-title`} className="wdth-heading mt-3 max-w-[40rem] text-[clamp(28px,3.4vw,44px)] font-[620] leading-[1.08] tracking-[-0.012em] text-ink">
          {title}
        </h2>
        {lede && <p className="mt-4 max-w-[38rem] text-[17px] leading-[1.55] text-ink-2">{lede}</p>}
        <div className="mt-10">{children}</div>
      </div>
    </section>
  );
}
