"use client";

/* The 3D property map: every Dubai building from Overture (ODbL), extruded to its published or
   estimated height. Two views: "Realistic" (illustrative colours and window textures) and
   "Height data" (colour shows how well each height is known). Select a building to see its
   facts, the places inside it, a link to its Google Maps page and, once DLD records are imported
   and linked, its registered sales and rents.
   Deep links: /explore/map?select=<building id>&at=<lon>,<lat>; the map position is kept in the
   URL hash, so any view can be shared. */

import "maplibre-gl/dist/maplibre-gl.css";

import Link from "next/link";
import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";

import { aed } from "@/lib/communities";
import { BUILDING_LAYERS, type BuildingView, addBuildingLayers, ensureWindowImages, setBuildingView, setHighlighted, setSky } from "@/lib/building-style";
import {
  type BuildingProps,
  type BuildingRecords,
  COLORS,
  type Labels,
  type MapIndex,
  type NameRow,
  type PlacesInside,
  cellKeyOf,
  getJSON,
  zoomFor,
} from "@/lib/map-data";
import { BASEMAP, type GeoJSONSource, Map as MapLibre, type MapLayerMouseEvent, NavigationControl } from "@/lib/maplibre";

import BuildingPanel from "./building-panel";

const MIN_ZOOM = 13;
const MAX_CELLS = 64;
const num1 = new Intl.NumberFormat("en-AE", { maximumFractionDigits: 1 });

type Feature = GeoJSON.Feature<GeoJSON.Geometry, BuildingProps>;

interface Selected {
  id: string;
  props: BuildingProps;
  key: string;
  lon: number;
  lat: number;
  records: BuildingRecords | null;
  places: PlacesInside[string] | null;
}

const REALISTIC_LEGEND: [string, string][] = [
  ["#AFC2CE", "Towers: glass (illustrative)"],
  ["#E6D3B3", "Mid-rise: stone and render"],
  ["#EFE2C8", "Villas and low-rise"],
  [COLORS.records, "Has linked DLD records"],
  [COLORS.selected, "Selected"],
];

const LEGEND: [string, string][] = [
  [COLORS.published, "Published height"],
  [COLORS.estimated, "Estimated from floors (× 3.2 m)"],
  [COLORS.grid, "Estimated from 100 m grid (GHSL 2018)"],
  [COLORS.unknown, "Height unknown (drawn at 6 m)"],
  [COLORS.records, "Has linked DLD records"],
];

export default function PropertyMap() {
  const box = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MapLibre | null>(null);
  const startHash = useRef<string | null>(null);
  const store = useRef({
    index: null as MapIndex | null,
    cells: new Map<string, Feature[]>(),
    pending: new Map<string, Promise<void>>(),
    records: new Map<string, Record<string, BuildingRecords>>(),
    visible: [] as string[],
    hover: null as string | number | null,
    marked: [] as string[],
    view: "realistic" as BuildingView,
    places: new Map<string, PlacesInside>(),
  });
  const [index, setIndex] = useState<MapIndex | null>(null);
  const [status, setStatus] = useState("Loading buildings…");
  const [selected, setSelected] = useState<Selected | null>(null);
  const [demo, setDemo] = useState(false);
  const [view, setView] = useState<BuildingView>("realistic");
  const [labels, setLabels] = useState<Labels | null>(null);
  const [error, setError] = useState<string | null>(null);
  const reduced = useMemo(() => typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches, []);

  const loadCell = useCallback((key: string) => {
    const s = store.current;
    if (s.cells.has(key)) return Promise.resolve();
    if (s.pending.has(key)) return s.pending.get(key)!;
    const p = getJSON<GeoJSON.FeatureCollection<GeoJSON.Geometry, BuildingProps>>(`cells/${key}.json`)
      .then((fc) => void s.cells.set(key, fc.features as Feature[]))
      .catch(() => void s.cells.set(key, []))
      .finally(() => s.pending.delete(key));
    s.pending.set(key, p);
    return p;
  }, []);

  /* ---------- selection ---------- */

  /** Textured buildings draw selection and hover from the plain layer. */
  const relight = useCallback(() => {
    const map = mapRef.current;
    const s = store.current;
    if (!map) return;
    setHighlighted(map, s.view, s.hover != null ? [...s.marked, String(s.hover)] : s.marked);
  }, []);

  const mark = useCallback(
    (ids: string[], on: boolean) => {
      const map = mapRef.current;
      if (!map || !map.getSource("buildings")) return;
      for (const id of ids) map.setFeatureState({ source: "buildings", id }, { selected: on });
      relight();
    },
    [relight],
  );

  const partsOf = useCallback((p: BuildingProps, key: string) => {
    const owner = p.pid || p.id;
    const s = store.current;
    const ids = [...new Set([key, ...s.visible])]
      .flatMap((k) => s.cells.get(k) ?? [])
      .filter((f) => f.properties.id === owner || f.properties.pid === owner)
      .map((f) => f.properties.id);
    return ids.length ? ids : [p.id];
  }, []);

  const moveTo = useCallback(
    (center: [number, number], zoom: number) => {
      const map = mapRef.current;
      if (!map) return;
      const wide = window.innerWidth >= 768;
      const padding = wide
        ? { top: 80, bottom: 40, left: 20, right: Math.min(440, window.innerWidth * 0.5) }
        : { top: 80, bottom: Math.round(window.innerHeight * 0.45), left: 20, right: 20 };
      const opts = { center, zoom, pitch: 58, padding };
      if (reduced) map.jumpTo(opts);
      else map.flyTo({ ...opts, speed: 0.9, curve: 1.3, essential: true });
    },
    [reduced],
  );

  const loadRecords = useCallback(async (key: string) => {
    const s = store.current;
    if (s.records.has(key)) return s.records.get(key)!;
    let recs: Record<string, BuildingRecords> = {};
    if ((s.index?.cells[key]?.records ?? 0) > 0) {
      recs = await getJSON<Record<string, BuildingRecords>>(`records/${key}.json`).catch(() => ({}));
    }
    s.records.set(key, recs);
    return recs;
  }, []);

  const loadPlaces = useCallback(async (key: string) => {
    const s = store.current;
    if (!s.places.has(key)) s.places.set(key, await getJSON<PlacesInside>(`places/${key}.json`).catch(() => ({})));
    return s.places.get(key)!;
  }, []);

  const select = useCallback(
    async (p: BuildingProps, lon: number, lat: number) => {
      const s = store.current;
      if (!s.index) return;
      const key = cellKeyOf(s.index.cell_deg, lon, lat);
      mark(s.marked, false);
      s.marked = partsOf(p, key);
      mark(s.marked, true);
      setSelected({ id: p.id, props: p, key, lon, lat, records: null, places: null });
      moveTo([lon, lat], zoomFor(p.h));
      const owner = p.pid || p.id; // a tower drawn from its parts: records and places belong to the whole building
      const [recs, places] = await Promise.all([loadRecords(key), p.pl ? loadPlaces(key) : Promise.resolve({} as PlacesInside)]);
      setSelected((cur) => (cur && cur.id === p.id ? { ...cur, records: recs[owner] ?? null, places: places[owner] ?? null } : cur));
    },
    [loadPlaces, loadRecords, mark, moveTo, partsOf],
  );

  const close = useCallback(() => {
    mark(store.current.marked, false);
    store.current.marked = [];
    setSelected(null);
  }, [mark]);

  /** Load the building's cell, find the building (its tallest part for towers), then select it. */
  const goTo = useCallback(
    async (id: string, lon: number, lat: number, h: number, fallback?: Partial<BuildingProps>) => {
      const s = store.current;
      if (!mapRef.current || !s.index) return;
      const key = cellKeyOf(s.index.cell_deg, lon, lat);
      await loadCell(key);
      const f = (s.cells.get(key) ?? [])
        .filter((x) => x.properties.id === id || x.properties.pid === id)
        .sort((a, b) => b.properties.h - a.properties.h)[0];
      select(f ? f.properties : { id, h, b: "u", ...fallback }, lon, lat);
    },
    [loadCell, select],
  );

  /* ---------- map lifecycle ---------- */

  useEffect(() => {
    if (!box.current) return;
    const s = store.current;
    // Start from a shared view (#zoom/lat/lng/bearing/pitch) when the URL has one.
    // Removing a map clears the hash, so keep the first reading across React's development remount.
    startHash.current ??= window.location.hash;
    const [hz, hlat, hlng, hb, hp] = startHash.current.slice(1).split("/").map(Number);
    const fromHash = [hz, hlat, hlng].every(Number.isFinite);
    const map = new MapLibre({
      container: box.current,
      style: BASEMAP,
      center: fromHash ? [hlng, hlat] : [55.1386, 25.0805], // default: Dubai Marina
      zoom: fromHash ? hz : 15.4,
      pitch: fromHash && Number.isFinite(hp) ? hp : 62,
      bearing: fromHash && Number.isFinite(hb) ? hb : -28,
      maxPitch: 80,
      hash: true,
      attributionControl: { compact: true },
    });
    mapRef.current = map;
    if (process.env.NODE_ENV === "development") (window as unknown as { __propintelMap?: MapLibre }).__propintelMap = map; // debugging aid
    map.addControl(new NavigationControl({ visualizePitch: true }), "bottom-right");

    const visibleKeys = () => {
      const b = map.getBounds();
      const c = map.getCenter();
      return Object.entries(s.index!.cells)
        .filter(([, v]) => v.bounds[2] >= b.getWest() && v.bounds[0] <= b.getEast() && v.bounds[3] >= b.getSouth() && v.bounds[1] <= b.getNorth())
        .map(([k, v]) => [k, Math.hypot((v.bounds[0] + v.bounds[2]) / 2 - c.lng, (v.bounds[1] + v.bounds[3]) / 2 - c.lat)] as const)
        .sort((a, b2) => a[1] - b2[1])
        .slice(0, MAX_CELLS)
        .map(([k]) => k);
    };

    let token = 0;
    const refresh = async () => {
      if (!s.index) return;
      const source = map.getSource("buildings") as GeoJSONSource | undefined;
      if (!source) return;
      if (map.getZoom() < MIN_ZOOM) {
        setStatus(`Zoom in to see buildings (${aed.format(s.index.buildings)} in Dubai).`);
        source.setData({ type: "FeatureCollection", features: [] });
        s.visible = [];
        return;
      }
      const mine = ++token;
      const keys = visibleKeys();
      await Promise.all(keys.map(loadCell));
      if (mine !== token) return;
      s.visible = keys;
      const features = keys.flatMap((k) => s.cells.get(k) ?? []);
      ensureWindowImages(map, features);
      source.setData({ type: "FeatureCollection", features });
      for (const id of s.marked) map.setFeatureState({ source: "buildings", id }, { selected: true });
      setStatus(`${aed.format(features.length)} buildings in view · ${aed.format(s.index.buildings)} in Dubai`);
    };

    map.on("load", async () => {
      setSky(map);
      addBuildingLayers(map, s.view);
      getJSON<Labels>("labels.json").then(setLabels).catch(() => setLabels({ areas: [], streets: [] }));
      try {
        s.index = await getJSON<MapIndex>("index.json");
      } catch {
        setError("Building data not found. Run backend/app/maps/export_buildings.py to export it.");
        setStatus("Building data unavailable");
        return;
      }
      setIndex(s.index);
      await refresh();
      // Deep link from elsewhere in the app: ?select=<id>&at=<lon>,<lat>
      const q = new URLSearchParams(window.location.search);
      const id = q.get("select");
      const at = q.get("at")?.split(",").map(Number);
      if (id && at && at.length === 2 && at.every(Number.isFinite)) goTo(id, at[0], at[1], Number(q.get("h")) || 40);
    });

    map.on("moveend", refresh);
    map.on("mousemove", BUILDING_LAYERS, (e: MapLayerMouseEvent) => {
      const id = e.features?.[0]?.id ?? null;
      if (id === s.hover) return;
      if (s.hover != null) map.setFeatureState({ source: "buildings", id: s.hover }, { hover: false });
      s.hover = id;
      if (id != null) map.setFeatureState({ source: "buildings", id }, { hover: true });
      if (e.features?.[0]?.properties?.w || s.view !== "realistic") relight();
      map.getCanvas().style.cursor = "pointer";
    });
    map.on("mouseleave", BUILDING_LAYERS, () => {
      if (s.hover != null) map.setFeatureState({ source: "buildings", id: s.hover }, { hover: false });
      s.hover = null;
      relight();
      map.getCanvas().style.cursor = "";
    });
    map.on("click", BUILDING_LAYERS, (e: MapLayerMouseEvent) => {
      const f = e.features?.[0];
      if (f) select(f.properties as BuildingProps, e.lngLat.lng, e.lngLat.lat);
    });

    return () => {
      map.remove();
      mapRef.current = null;
    };
    // The map is created once; callbacks it uses are stable.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    store.current.view = view;
    if (map && map.getLayer("buildings-3d")) setBuildingView(map, view, store.current.marked);
  }, [view]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") close();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [close]);

  return (
    <div className="fixed inset-0 overflow-hidden bg-bg">
      {/* MapLibre's CSS sets position: relative on its container, so size it from a wrapper. */}
      <div className="absolute inset-0">
        <div ref={box} className="h-full w-full" role="region" aria-label="3D map of Dubai buildings" />
      </div>

      <header className="pointer-events-none absolute inset-x-0 top-0 z-30 p-3 sm:p-4">
        <div className="glass pointer-events-auto flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-2.5">
          <Link href="/" className="wdth-heading text-[16px] font-[680] text-ink">
            PropIntel <span className="text-accent">UAE</span>
          </Link>
          <h1 className="text-[14px] text-ink-2 max-sm:hidden">Property map</h1>
          <div className="order-last w-full sm:order-none sm:ml-auto sm:w-[340px]">
            <Search onPick={(n) => goTo(n[0], n[3], n[4], n[5], { n: n[1], na: n[2] })} />
          </div>
          <div role="radiogroup" aria-label="Building view" className="flex gap-1 rounded-full bg-muted p-1">
            {(
              [
                ["realistic", "Realistic"],
                ["data", "Height data"],
              ] as const
            ).map(([v, label]) => (
              <button
                key={v}
                role="radio"
                aria-checked={view === v}
                onClick={() => setView(v)}
                className={`h-8 rounded-full px-3 text-[13px] transition-colors duration-150 ${view === v ? "bg-surface font-[560] text-ink shadow-[var(--shadow-1)]" : "text-ink-2"}`}
              >
                {label}
              </button>
            ))}
          </div>
          <label className="ml-auto flex cursor-pointer items-center gap-2 text-[13px] text-ink-2 sm:ml-0">
            <input type="checkbox" checked={demo} onChange={(e) => setDemo(e.target.checked)} className="h-4 w-4 accent-[var(--sand)]" />
            Demo data
          </label>
        </div>
      </header>

      {selected && index && (
        <div className="pointer-events-none absolute inset-x-3 bottom-3 z-20 flex max-h-[58svh] items-end md:items-start md:inset-x-auto md:bottom-4 md:right-4 md:top-[84px] md:max-h-none">
          <BuildingPanel
            props={selected.props}
            records={selected.records}
            places={selected.places}
            lon={selected.lon}
            lat={selected.lat}
            labels={labels}
            index={index}
            demo={demo}
            onClose={close}
          />
        </div>
      )}

      <details
        open
        className={`glass glass-solid absolute bottom-8 left-3 z-10 w-[min(290px,calc(100vw-24px))] p-4 text-[12px] sm:left-4 ${selected ? "max-md:hidden" : ""}`}
      >
        <summary className="cursor-pointer text-[13px] font-[600] text-ink">{view === "realistic" ? "Buildings" : "Building height"}</summary>
        <ul className="mt-2 flex flex-col gap-1.5 text-ink-2">
          {(view === "realistic" ? REALISTIC_LEGEND : LEGEND).map(([c, l]) => (
            <li key={l} className="flex items-center gap-2">
              <i aria-hidden className="h-3 w-3 rounded-[3px] border border-line" style={{ background: c }} />
              {l}
            </li>
          ))}
        </ul>
        {view === "realistic" && (
          <p className="mt-2 text-ink-3">Colours and windows are illustrative, not surveyed. Switch to Height data to see how each height is known.</p>
        )}
        <p className="figures mt-3 text-ink-3" role="status">
          {status}
        </p>
        {error && <p className="mt-2 text-sand-ink">{error}</p>}
      </details>

      {index && (
        <p className="absolute bottom-1 left-3 z-10 max-w-[70vw] truncate text-[10px] text-ink-3 sm:left-4">
          {[...index.credits, "Records: Dubai Land Department via Dubai Data (when imported)"].join(" · ")}
        </p>
      )}
    </div>
  );
}

/* ---------- search (ARIA combobox) ---------- */

function Search({ onPick }: { onPick: (n: NameRow) => void }) {
  const [names, setNames] = useState<NameRow[] | null>(null);
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const listId = useId();
  const load = () => {
    if (!names) getJSON<NameRow[]>("names.json").then(setNames).catch(() => setNames([]));
  };
  const matches = useMemo(() => {
    const t = q.trim().toLowerCase();
    if (t.length < 2 || !names) return [];
    return names.filter((n) => (n[1] ?? "").toLowerCase().includes(t) || (n[2] ?? "").includes(t)).slice(0, 8);
  }, [q, names]);
  const pick = (n: NameRow) => {
    setQ(n[1] || n[2] || "");
    setOpen(false);
    onPick(n);
  };
  const showList = open && q.trim().length >= 2;

  return (
    <div className="relative">
      <label htmlFor={`${listId}-q`} className="sr-only">
        Search buildings by name
      </label>
      <input
        id={`${listId}-q`}
        type="search"
        role="combobox"
        aria-expanded={showList}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={active >= 0 ? `${listId}-${active}` : undefined}
        autoComplete="off"
        placeholder="Search a building, e.g. Marina Tower"
        value={q}
        onFocus={() => {
          load();
          setOpen(true);
        }}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
        onChange={(e) => {
          setQ(e.target.value);
          setActive(-1);
          setOpen(true);
        }}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown" || e.key === "ArrowUp") {
            e.preventDefault();
            if (!matches.length) return;
            setActive((a) => (a + (e.key === "ArrowDown" ? 1 : -1) + matches.length) % matches.length);
          } else if (e.key === "Enter" && matches.length) {
            e.preventDefault();
            pick(matches[Math.max(active, 0)]);
          } else if (e.key === "Escape") {
            setOpen(false);
          }
        }}
        className="h-10 w-full rounded-full border border-line bg-surface px-4 text-[14px] text-ink outline-none placeholder:text-ink-3 focus:border-accent"
      />
      {showList && (
        <ul id={listId} role="listbox" aria-label="Matching buildings" className="glass glass-solid absolute inset-x-0 top-12 z-40 max-h-[50vh] overflow-auto p-1.5">
          {!names && <li className="px-3 py-2 text-[13px] text-ink-3">Loading names…</li>}
          {names && matches.length === 0 && <li className="px-3 py-2 text-[13px] text-ink-3">No named building matches</li>}
          {matches.map((n, i) => (
            <li
              key={n[0]}
              id={`${listId}-${i}`}
              role="option"
              aria-selected={i === active}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => pick(n)}
              className={`flex cursor-pointer items-center justify-between gap-3 rounded-lg px-3 py-2 text-[14px] ${i === active ? "bg-accent-soft" : "hover:bg-muted"}`}
            >
              <span className="truncate">
                {n[1] || n[2]}
                {n[6] === "p" && <span className="ml-2 text-[11px] text-ink-3">from a place inside</span>}
              </span>
              <small className="figures shrink-0 text-ink-3">{num1.format(n[5])} m</small>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
