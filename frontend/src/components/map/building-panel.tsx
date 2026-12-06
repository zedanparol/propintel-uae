"use client";

/* The selected building: what is known about it, how well, and its registered sales and rents
   once DLD records are linked. Availability is never shown from a source we do not have. */

import type { ReactNode } from "react";

import { aed } from "@/lib/communities";
import {
  BASIS,
  type BuildingProps,
  type BuildingRecords,
  type Labels,
  type MapIndex,
  type PlacesInside,
  demoFor,
  describe,
  googleMapsUrl,
} from "@/lib/map-data";

const num1 = new Intl.NumberFormat("en-AE", { maximumFractionDigits: 1 });

function Pill({ kind, children }: { kind: "record" | "calc" | "demo" | "estimate"; children: ReactNode }) {
  const styles = {
    record: "bg-accent-soft text-accent",
    calc: "bg-muted text-ink-2",
    estimate: "bg-muted text-ink-2",
    demo: "bg-[color-mix(in_oklab,var(--sand)_22%,white)] text-sand-ink",
  };
  return <span className={`ml-1.5 inline-block rounded-full px-2 py-0.5 align-middle text-[11px] font-[600] ${styles[kind]}`}>{children}</span>;
}

function Block({ title, children }: { title: ReactNode; children: ReactNode }) {
  return (
    <section className="mt-5 border-t border-line pt-4">
      <h3 className="text-[14px] font-[600] text-ink">{title}</h3>
      <div className="mt-2">{children}</div>
    </section>
  );
}

const Note = ({ children }: { children: ReactNode }) => <p className="text-[13px] leading-[1.55] text-ink-2">{children}</p>;

function Records({ index, rec }: { index: MapIndex; rec: BuildingRecords | null }) {
  if (index.records.status !== "loaded") {
    return (
      <Block title="Registered sales and rents">
        <Note>
          DLD records are not loaded yet. Once the Dubai Data files are imported, registered sales and rents linked to this
          building appear here. Switch on <b>Demo data</b> to preview the layout.
        </Note>
      </Block>
    );
  }
  if (!rec) {
    return (
      <Block title="Registered sales and rents">
        <Note>
          No DLD records are linked to this building. A link needs an exact match of a unique building name, so many
          buildings stay unlinked rather than risk a wrong match.
        </Note>
      </Block>
    );
  }
  return (
    <>
      <Block title={<>Registered sales<Pill kind="record">DLD record</Pill></>}>
        {rec.median_price_per_sqft_recent != null && (
          <>
            <p className="figures text-[22px] font-[620] text-ink">
              AED {aed.format(rec.median_price_per_sqft_recent)}
              <span className="ml-2 text-[13px] font-[400] text-ink-2">median per sq ft</span>
              <Pill kind="calc">Calculated</Pill>
            </p>
            <Note>
              {rec.median_window}; {aed.format(rec.market_sales_count)} market sales of {aed.format(rec.sales_count)} registered
              transactions.
            </Note>
          </>
        )}
        <ul className="figures mt-3 flex flex-col gap-2">
          {rec.sales.map((s, i) => (
            <li key={i} className={`rounded-xl border p-3 text-[13px] ${s.flagged ? "border-[color-mix(in_oklab,var(--sand)_60%,white)]" : "border-line"}`}>
              <div className="flex justify-between">
                <b className="text-ink">AED {s.amount_aed != null ? aed.format(s.amount_aed) : "—"}</b>
                <span className="text-ink-3">{s.date}</span>
              </div>
              <p className="mt-1 text-ink-3">
                {[s.type, s.procedure, s.rooms ?? "rooms n/a", s.size_sqft != null ? `${aed.format(s.size_sqft)} sq ft` : "size n/a"]
                  .filter(Boolean)
                  .join(" · ")}
                {s.price_per_sqft != null ? ` · AED ${aed.format(s.price_per_sqft)}/sq ft` : ""}
                {s.flagged ? " · flagged as suspicious" : ""}
              </p>
            </li>
          ))}
        </ul>
      </Block>
      {rec.rents && (
        <Block title={<>Rents, whole project<Pill kind="record">DLD record</Pill></>}>
          <Note>
            {rec.rents.level}. {aed.format(rec.rents.contracts)} contracts, {rec.rents.period}.
          </Note>
          <table className="figures mt-2 w-full text-[13px]">
            <thead className="text-left text-ink-3">
              <tr>
                <th className="py-1 font-[500]">Bedrooms</th>
                <th className="py-1 text-right font-[500]">Median annual rent</th>
                <th className="py-1 text-right font-[500]">Contracts</th>
              </tr>
            </thead>
            <tbody>
              {rec.rents.median_annual_rent_by_bedrooms.map((x) => (
                <tr key={x.bedrooms} className="border-t border-line">
                  <td className="py-1.5">{x.bedrooms === 0 ? "Studio" : x.bedrooms}</td>
                  <td className="py-1.5 text-right">AED {aed.format(x.median_aed)}</td>
                  <td className="py-1.5 text-right text-ink-2">{x.contracts}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-1 text-[11px] text-ink-3">Medians are calculated from the registered contracts.</p>
        </Block>
      )}
    </>
  );
}

function Demo({ p }: { p: BuildingProps }) {
  const d = demoFor(p);
  return (
    <>
      <p className="mt-5 rounded-xl border border-[color-mix(in_oklab,var(--sand)_55%,white)] bg-[color-mix(in_oklab,var(--sand)_14%,white)] p-3 text-[13px] text-sand-ink">
        <b>Demo data.</b> Made-up figures to preview the layout. They are not real records or listings.
      </p>
      <Block title={<>Availability<Pill kind="demo">Demo data</Pill></>}>
        <p className="figures text-[22px] font-[620]">
          {d.available}
          <span className="ml-2 text-[13px] font-[400] text-ink-2">of {d.units} units listed (made up)</span>
        </p>
      </Block>
      <Block title={<>Registered sales<Pill kind="demo">Demo data</Pill></>}>
        <p className="figures text-[22px] font-[620]">
          AED {aed.format(d.medianPpsf)}
          <span className="ml-2 text-[13px] font-[400] text-ink-2">median per sq ft (made up)</span>
        </p>
        <ul className="figures mt-3 flex flex-col gap-2">
          {d.sales.map((s, i) => (
            <li key={i} className="rounded-xl border border-line p-3 text-[13px]">
              <div className="flex justify-between">
                <b>AED {aed.format(s.price)}</b>
                <span className="text-ink-3">{s.date}</span>
              </div>
              <p className="mt-1 text-ink-3">
                Sales · {s.rooms} · {aed.format(s.size)} sq ft · AED {aed.format(s.ppsf)}/sq ft · <b>Demo data</b>
              </p>
            </li>
          ))}
        </ul>
      </Block>
      <Block title={<>Rents<Pill kind="demo">Demo data</Pill></>}>
        <table className="figures w-full text-[13px]">
          <tbody>
            {d.rents.map((r) => (
              <tr key={r.rooms} className="border-t border-line first:border-0">
                <td className="py-1.5">{r.rooms}</td>
                <td className="py-1.5 text-right">
                  AED {aed.format(r.rent)} <b className="text-sand-ink">(Demo data)</b>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Block>
    </>
  );
}

const humanise = (category: string | null) => (category ? category.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase()) : null);

function Places({ places, area }: { places: PlacesInside[string]; area: string | null }) {
  return (
    <Block title={`Places inside (${places.n})`}>
      <ul className="flex flex-col divide-y divide-line">
        {places.top.map(([name, category, website], i) => (
          <li key={i} className="flex items-start justify-between gap-3 py-2 text-[13px]">
            <div className="min-w-0">
              <p className="truncate font-[520] text-ink">{name}</p>
              <p className="text-ink-3">{humanise(category)}</p>
            </div>
            <div className="flex shrink-0 gap-2 text-[12px]">
              {website && /^https?:\/\//.test(website) && (
                <a href={website} target="_blank" rel="noopener noreferrer nofollow" className="text-accent hover:underline">
                  Website
                </a>
              )}
              <a
                href={googleMapsUrl({ name, area, lon: 0, lat: 0 })}
                target="_blank"
                rel="noopener noreferrer"
                className="text-accent hover:underline"
              >
                Reviews
              </a>
            </div>
          </li>
        ))}
      </ul>
      {places.n > places.top.length && <p className="mt-1 text-[12px] text-ink-3">and {places.n - places.top.length} more.</p>}
      <p className="mt-2 text-[11px] text-ink-3">Places: Overture Maps Foundation (CDLA-Permissive-2.0, Apache-2.0, CC0).</p>
    </Block>
  );
}

export default function BuildingPanel({
  props: p,
  records,
  places,
  lon,
  lat,
  labels,
  index,
  demo,
  onClose,
}: {
  props: BuildingProps;
  records: BuildingRecords | null;
  places: PlacesInside[string] | null;
  lon: number;
  lat: number;
  labels: Labels | null;
  index: MapIndex;
  demo: boolean;
  onClose: () => void;
}) {
  const basis = BASIS[p.b] ?? BASIS.u;
  const d = describe(p, labels);
  const name = d.title;
  return (
    <aside
      aria-live="polite"
      aria-label={`Details for ${name}`}
      className="glass glass-solid pointer-events-auto flex max-h-[52svh] w-full md:max-h-full flex-col overflow-hidden md:w-[400px]"
    >
      <div className="flex items-start justify-between gap-3 border-b border-line p-5 pb-4">
        <div className="min-w-0">
          <h2 className="wdth-condensed text-[22px] font-[620] leading-tight text-ink">{name}</h2>
          {p.na && p.n && (
            <p lang="ar" dir="rtl" className="mt-1 text-[15px] text-ink-2">
              {p.na}
            </p>
          )}
          <p className="mt-1.5 text-[12px] leading-snug text-ink-3">
            {d.nameSource === "building" && "Name from the building data (Overture)."}
            {d.nameSource === "place" && "Name from a place inside it (Overture Places). It may be a tenant's name rather than the building's own."}
            {!d.named && "No name in open data, so this is a description: type and location."}
          </p>
          <p className="mt-0.5 text-[11px] text-ink-3">
            Overture id {String(p.pid || p.id).slice(0, 8)}…{p.pid ? " · tower drawn part by part; height is this part's" : ""}
          </p>
        </div>
        <button aria-label="Close building details" onClick={onClose} className="-mr-1 h-9 w-9 shrink-0 rounded-full text-[20px] text-ink-3 hover:bg-muted">
          ×
        </button>
      </div>
      <div className="overflow-y-auto p-5 pt-4">
        <dl className="figures grid grid-cols-3 gap-2">
          {[
            [`${num1.format(p.h)} m`, basis.label],
            [p.f ?? "—", "Floors"],
            [basis.short, "Height basis"],
          ].map(([v, l]) => (
            <div key={String(l)} className="flex flex-col-reverse rounded-xl bg-muted p-2.5">
              <dt className="mt-0.5 text-[11px] leading-tight text-ink-3">{l}</dt>
              <dd className="text-[17px] font-[620] text-ink">{v}</dd>
            </div>
          ))}
        </dl>
        <p className="mt-3 text-[12px] leading-[1.5] text-ink-3">
          {basis.note}
          {p.b !== "p" && <Pill kind="estimate">Estimate</Pill>}
        </p>

        <dl className="mt-4 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-[13px]">
          <dt className="text-ink-3">Type</dt>
          <dd className="text-right text-ink">{d.kind}</dd>
          <dt className="text-ink-3">Area</dt>
          <dd className="text-right text-ink">{d.area ?? "Not in the area data"}</dd>
          <dt className="text-ink-3">Nearest named street</dt>
          <dd className="text-right text-ink">{d.street ?? "None within about 70 m"}</dd>
        </dl>

        <Block title="Reviews and ratings">
          <a
            href={googleMapsUrl({ name: d.named ? name : null, area: d.area, lon, lat })}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex h-10 items-center gap-2 rounded-full border border-line bg-surface px-4 text-[14px] font-[560] text-accent transition-transform duration-150 ease-[var(--ease-out)] hover:bg-muted active:scale-[0.97]"
          >
            Open in Google Maps
            <span aria-hidden>↗</span>
          </a>
          <p className="mt-2 text-[12px] leading-[1.5] text-ink-3">
            Opens Google Maps in a new tab, where you can read its ratings and reviews. Google&apos;s terms do not allow
            its ratings to be shown on a non-Google map, so they are not copied here.
          </p>
        </Block>

        {places && places.n > 0 && <Places places={places} area={d.area} />}

        {demo ? (
          <Demo p={p} />
        ) : (
          <>
            <Block title="Availability">
              <Note>
                No licensed listings source, so whether flats are available now is not shown. Listing portals offer no public
                feed, and asking prices are never shown as sale prices.
              </Note>
            </Block>
            <Records index={index} rec={records} />
          </>
        )}
        <p className="mt-6 text-[11px] leading-[1.5] text-ink-3">
          Buildings: {index.buildings_version} (ODbL). Records: Dubai Land Department via Dubai Data, linked by {index.records.method}.
          Independent product; not affiliated with or endorsed by DLD.
        </p>
      </div>
    </aside>
  );
}
