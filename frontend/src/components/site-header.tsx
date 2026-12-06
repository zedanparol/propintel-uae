/* Landing header: wordmark plus section links. It sits over the hero map on a glass bar. Page links
   use next/link so they keep the site's base path (GitHub Pages serves it under /propintel-uae). */

import Link from "next/link";

const LINKS = [
  { href: "/explore/map", label: "Property map" },
  { href: "#market", label: "Market" },
  { href: "#returns", label: "Returns" },
  { href: "/analyst", label: "AI analyst" },
  { href: "#data", label: "Data" },
];

export default function SiteHeader() {
  return (
    <header className="pointer-events-none absolute inset-x-0 top-0 z-30 px-[clamp(12px,3vw,40px)] pt-4">
      <nav
        aria-label="Main"
        className="glass pointer-events-auto mx-auto flex h-14 max-w-[1400px] items-center justify-between gap-4 px-4 sm:px-5"
      >
        <a href="#top" className="wdth-heading text-[17px] font-[680] tracking-[-0.01em] text-ink">
          PropIntel <span className="text-accent">UAE</span>
        </a>
        <ul className="flex items-center gap-1 text-[14px] max-sm:hidden">
          {LINKS.map((l) => (
            <li key={l.href}>
              {l.href.startsWith("/") ? (
                <Link href={l.href} className="rounded-full px-3 py-2 text-ink-2 transition-colors duration-150 hover:bg-muted hover:text-ink">
                  {l.label}
                </Link>
              ) : (
                <a href={l.href} className="rounded-full px-3 py-2 text-ink-2 transition-colors duration-150 hover:bg-muted hover:text-ink">
                  {l.label}
                </a>
              )}
            </li>
          ))}
        </ul>
        <a
          href="#returns"
          className="rounded-full bg-accent px-4 py-2 text-[14px] font-[560] text-white transition-transform duration-150 ease-[var(--ease-out)] active:scale-[0.97] sm:hidden"
        >
          Yield
        </a>
      </nav>
    </header>
  );
}
