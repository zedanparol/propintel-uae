/* Landing page: the Real city hero, then the market ledger, the yield calculator, the analyst's
   steps and how the data is made. Community figures come from the API, or the labelled Demo set
   until DLD records are imported. */

import Link from "next/link";
import { Suspense } from "react";

import Hero from "@/components/hero/hero";
import AnalystSteps from "@/components/landing/analyst-steps";
import DataFlow from "@/components/landing/data-flow";
import MarketLedger from "@/components/landing/market-ledger";
import Section from "@/components/landing/section";
import YieldCalculator from "@/components/landing/yield-calculator";
import SiteFooter from "@/components/site-footer";
import SiteHeader from "@/components/site-header";
import { loadCommunities } from "@/lib/communities";

async function Content() {
  // Uncached on purpose: real figures appear as soon as the DLD import lands.
  const data = await loadCommunities(AbortSignal.timeout(2500));
  return (
    <>
      <Hero data={data} />
      <Section
        id="market"
        eyebrow="Market"
        title="Prices by community, from registered sales"
        lede="Medians over the latest twelve months of registered market sales, with the sample size beside every figure. Sort by any column."
      >
        <MarketLedger data={data} />
      </Section>
      <Section
        id="returns"
        eyebrow="Returns"
        title="Test the yield before you commit"
        lede="Enter your own numbers. The PropIntel finance engine calculates yield, cash flow and break-even occupancy, and shows the formula behind each result."
      >
        <YieldCalculator />
        <Link
          href="/portfolio"
          className="mt-6 inline-flex h-12 items-center rounded-full border border-line bg-surface px-6 text-[15px] font-[560] text-accent shadow-[var(--shadow-1)] transition-transform duration-150 ease-[var(--ease-out)] active:scale-[0.97]"
        >
          Simulate a whole portfolio
        </Link>
      </Section>
      <Section
        id="analyst"
        eyebrow="AI analyst"
        title="Specialists that can only use real tools"
        lede="Ask a question about a community and eleven steps run in order. Every number in the answer must come from a tool result: the validator removes any sentence whose numbers it cannot trace."
      >
        <AnalystSteps />
        <Link
          href="/analyst"
          className="mt-6 inline-flex h-12 items-center rounded-full bg-accent px-6 text-[15px] font-[560] text-white shadow-[var(--shadow-1)] transition-transform duration-150 ease-[var(--ease-out)] active:scale-[0.97]"
        >
          Ask the analyst
        </Link>
      </Section>
      <Section
        id="data"
        eyebrow="Data"
        title="Every figure starts as a registered record"
        lede="Open government and open map data only. If a source is missing, the page says so instead of filling the gap."
      >
        <DataFlow dldImported={!data.isDemo} />
        <Link
          href="/data"
          className="mt-6 inline-flex h-12 items-center rounded-full border border-line bg-surface px-6 text-[15px] font-[560] text-accent shadow-[var(--shadow-1)] transition-transform duration-150 ease-[var(--ease-out)] active:scale-[0.97]"
        >
          See every data source
        </Link>
      </Section>
    </>
  );
}

export default function Home() {
  return (
    <div id="top">
      <SiteHeader />
      <main>
        <Suspense fallback={<div className="h-[100svh] bg-bg" />}>
          <Content />
        </Suspense>
      </main>
      <SiteFooter />
    </div>
  );
}
