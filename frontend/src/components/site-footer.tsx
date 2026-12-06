export default function SiteFooter() {
  return (
    <footer className="border-t border-line px-[clamp(20px,5vw,72px)] py-12 text-[13px] text-ink-3">
      <div className="mx-auto grid max-w-[1240px] gap-8 md:grid-cols-[1fr_1.4fr]">
        <div>
          <p className="wdth-heading text-[16px] font-[680] text-ink">
            PropIntel <span className="text-accent">UAE</span>
          </p>
          <p className="mt-3 max-w-[26rem] leading-[1.6]">
            PropIntel outputs are informational. They are not an official or certified valuation, not financial advice,
            and not a guarantee of returns. Historical records describe past registered deals, not properties currently
            for sale.
          </p>
        </div>
        <div className="leading-[1.7]">
          <p className="font-[560] text-ink-2">Data and licences</p>
          <p>Dubai Land Department data via Dubai Data, under the Dubai Data Open Data Licence.</p>
          <p>Buildings © Overture Maps Foundation, ODbL. Basemap © OpenFreeMap, © OpenStreetMap contributors, ODbL.</p>
          <p>Height grid: GHSL GHS-BUILT-H R2023A, European Commission JRC, CC BY 4.0.</p>
          <p>Economic indicators: World Bank World Development Indicators, CC BY 4.0.</p>
        </div>
      </div>
    </footer>
  );
}
