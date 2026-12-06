"use client";

/* App navigation (design plan 6, "Application shell"): a 248px rail on desktop, a drawer on
   phones. Group labels are plain sentence-case words. */

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";

const GROUPS: { label: string; links: { href: string; label: string }[] }[] = [
  {
    label: "Market",
    links: [
      { href: "/overview", label: "Overview" },
      { href: "/explore", label: "Investment Explorer" },
      { href: "/market", label: "Market Intelligence" },
      { href: "/inflation", label: "Inflation Analysis" },
    ],
  },
  {
    label: "Analyse",
    links: [
      { href: "/analyst", label: "AI Property Analyst" },
      { href: "/valuation", label: "Property Valuation" },
      { href: "/explore/map", label: "Property map" },
      { href: "/#returns", label: "Rental Yield Calculator" },
      { href: "/portfolio", label: "Portfolio Simulator" },
    ],
  },
  {
    label: "Output",
    links: [{ href: "/reports", label: "Reports" }],
  },
  {
    label: "Data",
    links: [{ href: "/data", label: "Data sources" }],
  },
];

function Nav({ onNavigate }: { onNavigate?: () => void }) {
  const path = usePathname();
  return (
    <nav aria-label="App" className="flex flex-col gap-6">
      {GROUPS.map((g) => (
        <div key={g.label}>
          <p className="px-3 text-[12px] font-[560] text-ink-3">{g.label}</p>
          <ul className="mt-1.5 flex flex-col gap-0.5">
            {g.links.map((l) => {
              const active = !l.href.includes("#") && (path === l.href || (l.href !== "/explore" && path.startsWith(`${l.href}/`)));
              return (
                <li key={l.href}>
                  <Link
                    href={l.href}
                    onClick={onNavigate}
                    aria-current={active ? "page" : undefined}
                    className={`block rounded-lg px-3 py-2 text-[14px] transition-colors duration-150 ${active ? "bg-accent-soft font-[560] text-accent" : "text-ink-2 hover:bg-muted hover:text-ink"}`}
                  >
                    {l.label}
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </nav>
  );
}

const Wordmark = () => (
  <Link href="/" className="wdth-heading text-[17px] font-[680] tracking-[-0.01em] text-ink">
    PropIntel <span className="text-accent">UAE</span>
  </Link>
);

export default function Sidebar() {
  const [open, setOpen] = useState(false);
  const path = usePathname();
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open]);

  return (
    <>
      <aside className="sticky top-0 hidden h-dvh w-[248px] shrink-0 flex-col gap-8 border-r border-line bg-[color-mix(in_oklab,var(--bg)_70%,white)] px-3 py-5 lg:flex">
        <div className="px-3">
          <Wordmark />
        </div>
        <Nav />
        <p className="mt-auto px-3 text-[11px] leading-[1.5] text-ink-3">
          Informational only: not an official valuation, not financial advice.
        </p>
      </aside>

      <div className="sticky top-0 z-40 flex h-14 items-center gap-3 border-b border-line bg-[color-mix(in_oklab,var(--bg)_88%,transparent)] px-4 pt-[env(safe-area-inset-top)] backdrop-blur-md lg:hidden">
        <button
          type="button"
          aria-label="Open menu"
          aria-expanded={open}
          onClick={() => setOpen(true)}
          className="-ml-2 flex h-10 w-10 items-center justify-center rounded-full text-ink-2 hover:bg-muted"
        >
          <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden>
            <path d="M3 6h14M3 10h14M3 14h14" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
          </svg>
        </button>
        <Wordmark />
        <span className="ml-auto truncate text-[13px] text-ink-3">
          {GROUPS.flatMap((g) => g.links).find((l) => l.href === path)?.label ?? ""}
        </span>
      </div>

      {open && (
        <div className="fixed inset-0 z-50 lg:hidden" role="dialog" aria-modal="true" aria-label="Menu">
          <button type="button" aria-label="Close menu" className="absolute inset-0 bg-ink/25" onClick={() => setOpen(false)} />
          <div className="absolute inset-y-0 left-0 flex w-[min(300px,85vw)] flex-col gap-6 bg-bg px-3 pb-6 pt-[calc(env(safe-area-inset-top)+16px)] shadow-[var(--shadow-2)]">
            <div className="flex items-center justify-between px-3">
              <Wordmark />
              <button type="button" aria-label="Close menu" onClick={() => setOpen(false)} className="h-9 w-9 rounded-full text-[20px] text-ink-3 hover:bg-muted">
                ×
              </button>
            </div>
            <Nav onNavigate={() => setOpen(false)} />
          </div>
        </div>
      )}
    </>
  );
}
