/* How a figure is made, and where each source stands. Descriptions only: no counts are shown
   here because the API does not yet expose import statistics. */

const STEPS = [
  { n: "1", title: "Raw", text: "Files are kept exactly as downloaded, with source, retrieval date, reporting period and licence recorded." },
  { n: "2", title: "Validated", text: "Layouts are checked against the known Dubai Data columns. Damaged, duplicated or mismatched files are refused before anything is registered." },
  { n: "3", title: "Cleaned", text: "Duplicates are removed or flagged, outliers are judged within comparable segments, and every dropped row keeps its reason." },
  { n: "4", title: "Stored", text: "Cleaned data is written as a new dataset version. Raw files are never overwritten." },
];

export default function DataFlow({ dldImported }: { dldImported: boolean }) {
  const sources = [
    {
      name: "Dubai Land Department sales and rents",
      via: "Dubai Data",
      licence: "Dubai Data Open Data Licence",
      status: dldImported ? "Imported" : "Not imported yet: figures on this page are Demo data",
      ok: dldImported,
    },
    { name: "Building footprints and heights", via: "Overture Maps Foundation", licence: "ODbL", status: "Imported for Dubai", ok: true },
    { name: "Estimated heights where none are published", via: "GHSL GHS-BUILT-H R2023A (European Commission)", licence: "CC BY 4.0", status: "Imported", ok: true },
    { name: "UAE consumer prices and economy", via: "World Bank World Development Indicators", licence: "CC BY 4.0", status: "Imported", ok: true },
    { name: "Basemap", via: "OpenFreeMap, OpenStreetMap contributors", licence: "ODbL", status: "Loaded live", ok: true },
  ];
  return (
    <div className="grid gap-8 lg:grid-cols-[1.2fr_1fr]">
      <ol className="grid gap-3 sm:grid-cols-2">
        {STEPS.map((s) => (
          <li key={s.n} className="glass p-5">
            <span className="figures text-[13px] font-[600] text-sand-ink">{s.n}</span>
            <h3 className="wdth-condensed mt-1 text-[18px] font-[600] text-ink">{s.title}</h3>
            <p className="mt-2 text-[14px] leading-[1.5] text-ink-2">{s.text}</p>
          </li>
        ))}
      </ol>
      <div className="glass p-5">
        <h3 className="wdth-condensed text-[18px] font-[600]">Sources</h3>
        <ul className="mt-3 flex flex-col divide-y divide-line">
          {sources.map((s) => (
            <li key={s.name} className="py-3">
              <p className="text-[14px] font-[560] text-ink">{s.name}</p>
              <p className="mt-0.5 text-[13px] text-ink-3">
                {s.via} · {s.licence}
              </p>
              <p className={`mt-1 text-[13px] ${s.ok ? "text-ink-2" : "text-sand-ink"}`}>{s.status}</p>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
