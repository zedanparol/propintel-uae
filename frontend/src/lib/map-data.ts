/* The 3D property map's data: building cells (Overture, ODbL) exported by
   backend/app/maps/export_buildings.py, plus DLD records linked by building name once imported.
   Served locally by app/mapdata/[...path]/route.ts; on GitHub Pages as static files under the
   site's base path (NEXT_PUBLIC_BASE_PATH, "/propintel-uae" there, empty everywhere else). */

export const MAP_DATA = `${process.env.NEXT_PUBLIC_BASE_PATH ?? ""}/mapdata`;

export interface MapIndex {
  cell_deg: number;
  cells: Record<string, { count: number; bounds: [number, number, number, number]; records: number }>;
  buildings: number;
  buildings_version: string;
  records: { status: string; method: string; linked_buildings: number; source: string };
  credits: string[];
}

/** Feature properties as exported (backend/app/maps/export_buildings.py): id, height, height
 *  basis, name (ns "p" when taken from a place inside it), Arabic name, floors, parent building
 *  (towers drawn part by part), min height, linked-records flag, kind code, colour, window
 *  style, area and street indexes into labels.json, number of places inside. */
export interface BuildingProps {
  id: string;
  h: number;
  b: "p" | "e" | "g" | "u";
  n?: string | null;
  na?: string | null;
  ns?: "p";
  f?: number | null;
  pid?: string | null;
  mh?: number | null;
  r?: number;
  k?: string;
  c?: string;
  w?: "g" | "s";
  a?: number;
  s?: number;
  pl?: number;
}

/** names.json rows: [id, English name, Arabic name, lon, lat, height, source ("o" building data, "p" place)]. */
export type NameRow = [string, string | null, string | null, number, number, number, ("o" | "p")?];

/** labels.json: area and street names, [English, Arabic]. */
export interface Labels {
  areas: [string | null, string | null][];
  streets: [string | null, string | null][];
}

/** places/<cell>.json: per building, how many places are inside and the first few. */
export type PlacesInside = Record<string, { n: number; top: [string | null, string | null, string | null][] }>;

const KIND: Record<string, string> = {
  v: "Villa",
  a: "Residential building",
  c: "Commercial building",
  h: "Hotel",
  m: "Mall",
  i: "Industrial building",
  r: "Mosque or place of worship",
  e: "School or campus",
  d: "Hospital or clinic",
  t: "Transport building",
  o: "Outbuilding",
};

export function kindLabel(p: BuildingProps): string {
  if (p.k && p.k !== "u" && KIND[p.k]) {
    if (p.k === "a" && p.h >= 60) return "Residential tower";
    if (p.k === "c" && p.h >= 60) return "Office tower";
    return KIND[p.k];
  }
  if (p.h >= 60) return "Tower";
  if (p.h >= 12) return "Mid-rise building";
  return "Low-rise building";
}

const placeLabel = (pair: [string | null, string | null] | undefined) => (pair ? pair[0] || pair[1] : null);

/** Title for a building: its name when there is one, otherwise an honest description. */
export function describe(p: BuildingProps, labels: Labels | null) {
  const area = placeLabel(labels?.areas[p.a ?? -1]);
  const street = placeLabel(labels?.streets[p.s ?? -1]);
  const name = p.n || p.na || null;
  const kind = kindLabel(p);
  return {
    title: name ?? (area ? `${kind} · ${area}` : street ? `${kind} on ${street}` : kind),
    named: !!name,
    nameSource: !name ? null : p.ns === "p" ? "place" : "building",
    kind,
    area,
    street,
  };
}

/** Google Maps URL (documented Maps URLs, no key). Opens Google's own page, with its reviews. */
export function googleMapsUrl(query: { name?: string | null; area?: string | null; lon: number; lat: number }) {
  const q = query.name ? [query.name, query.area, "Dubai"].filter(Boolean).join(", ") : `${query.lat.toFixed(6)},${query.lon.toFixed(6)}`;
  return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(q)}`;
}

export interface SaleRecord {
  date: string;
  amount_aed: number | null;
  type?: string | null;
  procedure?: string | null;
  rooms?: string | null;
  size_sqft?: number | null;
  price_per_sqft?: number | null;
  flagged?: boolean;
}

export interface BuildingRecords {
  median_price_per_sqft_recent?: number | null;
  median_window?: string;
  market_sales_count: number;
  sales_count: number;
  sales: SaleRecord[];
  rents?: {
    level: string;
    contracts: number;
    period: string;
    median_annual_rent_by_bedrooms: { bedrooms: number; median_aed: number; contracts: number }[];
  } | null;
}

export async function getJSON<T>(path: string): Promise<T> {
  const res = await fetch(`${MAP_DATA}/${path}`, { cache: "no-cache" }); // exports overwrite files in place
  if (!res.ok) throw new Error(`${path}: ${res.status}`);
  return res.json() as Promise<T>;
}

export const COLORS = {
  // Pearl to stone by how well the height is known; sand = DLD records; navy = selected.
  published: "#FBF8F2",
  estimated: "#E6DCCB",
  grid: "#D3C8B6",
  unknown: "#B9BFC9",
  records: "#C9A46A",
  hover: "#9FB4CF",
  selected: "#1E3A5F",
};

export const BASIS: Record<BuildingProps["b"], { label: string; short: string; note: string }> = {
  p: { label: "Published height", short: "Published", note: "As published in the Overture building data." },
  e: { label: "Estimated from floors", short: "Estimate", note: "Floors × 3.2 m. An estimate, not a measurement." },
  g: {
    label: "Estimated from 100 m grid",
    short: "Estimate",
    note: "No height in the building data, so this is the average building height of its ~90 m grid cell in 2018 (GHSL, European Commission JRC, satellite-modelled). A neighbourhood estimate, not this building's measured height.",
  },
  u: { label: "Height unknown", short: "Unknown", note: "No height or floor count in the source; drawn at 6 m." },
};

export const cellKeyOf = (deg: number, lon: number, lat: number) => `${Math.floor(lon / deg)}_${Math.floor(lat / deg)}`;

/** Tall buildings need the camera further back to be seen whole. */
export const zoomFor = (height: number) => Math.min(17, Math.max(14.9, 17.4 - 0.5 * Math.log2(Math.max(height || 20, 20) / 25)));

/* ---------- Demo data: deterministic per building, always labelled, never mixed with records ---------- */

function seeded(str: string) {
  let h = 2166136261;
  for (const c of str) h = Math.imul(h ^ c.charCodeAt(0), 16777619);
  return () => ((h = Math.imul(h ^ (h >>> 15), 2246822507) ^ Math.imul(h ^ (h >>> 13), 3266489909)) >>> 0) / 4294967296;
}

export interface DemoBuilding {
  available: number;
  units: number;
  medianPpsf: number;
  sales: { date: string; rooms: string; size: number; ppsf: number; price: number }[];
  rents: { rooms: string; rent: number }[];
}

export function demoFor(p: BuildingProps): DemoBuilding {
  const rnd = seeded(p.id);
  const base = 1100 + rnd() * 1600;
  const rooms = ["Studio", "1 B/R", "2 B/R", "3 B/R"];
  const sales = Array.from({ length: 6 }, (_, i) => {
    const r = Math.floor(rnd() * 4);
    const size = [420, 760, 1180, 1650][r] * (0.9 + rnd() * 0.25);
    const ppsf = base * (0.88 + rnd() * 0.25);
    const month = 1 + Math.floor(rnd() * 12);
    return { date: `${2026 - Math.floor(i / 2)}-${String(month).padStart(2, "0")}`, rooms: rooms[r], size, ppsf, price: size * ppsf };
  }).sort((a, b) => b.date.localeCompare(a.date));
  const units = Math.max(4, Math.round((p.f || 20) * (2 + rnd() * 4)));
  return {
    available: Math.floor(rnd() * 5),
    units,
    medianPpsf: base,
    sales,
    rents: rooms.map((r, i) => ({ rooms: r, rent: (45000 + i * 38000) * (0.8 + rnd() * 0.5) })),
  };
}
