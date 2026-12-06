/* How buildings are drawn, shared by the landing hero and the property map.

   Two views:
   - "realistic": each building's exported colour (Overture facade colour, or a Dubai palette by
     kind and height), window textures on mid-rise (stone) and towers (glass), a warm ground and
     Gulf-blue water, warmer sunlight. The look is illustrative: colours are not surveyed.
   - "data": colour shows how well the height is known (published, estimated, unknown), the
     evidence view.
   Window textures are generated in the browser (no image downloads), one per colour, on demand. */

import type { ExpressionSpecification, FilterSpecification, Map as MapLibre } from "maplibre-gl";

import { COLORS } from "@/lib/map-data";

export type BuildingView = "realistic" | "data";

const SOURCE = "buildings";
export const BASE_LAYER = "buildings-3d";
const WINDOW_LAYER = "buildings-windows";
/** Both building layers: listen to clicks and hover on these. */
export const BUILDING_LAYERS = [BASE_LAYER, WINDOW_LAYER];

const FALLBACK = "#EDE3D1";

const realisticColour: ExpressionSpecification = [
  "case",
  ["boolean", ["feature-state", "selected"], false],
  COLORS.selected,
  ["boolean", ["feature-state", "hover"], false],
  COLORS.hover,
  ["==", ["get", "r"], 1],
  COLORS.records,
  ["coalesce", ["get", "c"], FALLBACK],
];

const dataColour: ExpressionSpecification = [
  "case",
  ["boolean", ["feature-state", "selected"], false],
  COLORS.selected,
  ["boolean", ["feature-state", "hover"], false],
  COLORS.hover,
  ["==", ["get", "r"], 1],
  COLORS.records,
  ["==", ["get", "b"], "p"],
  COLORS.published,
  ["==", ["get", "b"], "e"],
  COLORS.estimated,
  ["==", ["get", "b"], "g"],
  COLORS.grid,
  COLORS.unknown,
];

/* ---------- window textures ---------- */

function shade(hex: string, amount: number): [number, number, number] {
  const n = parseInt(hex.replace("#", ""), 16);
  const f = (c: number) => Math.max(0, Math.min(255, Math.round(c + amount * (amount > 0 ? 255 - c : c))));
  return [f((n >> 16) & 255), f((n >> 8) & 255), f(n & 255)];
}

/** A 32 × 32 tile: glass curtain wall (bands and mullions) or rendered wall with punched windows. */
function windowTile(style: string, hex: string): { width: number; height: number; data: Uint8Array } {
  const size = 32;
  const data = new Uint8Array(size * size * 4);
  const base = shade(hex, 0);
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      let c = base;
      if (style === "g") {
        // floor bands every 8 px, a mullion every 8 px, a soft sky reflection in each pane
        if (y % 8 === 0) c = shade(hex, -0.16);
        else if (x % 8 === 0) c = shade(hex, -0.06);
        else if (y % 8 === 1 || y % 8 === 2) c = shade(hex, 0.22);
      } else {
        // stone: windows 4 px wide and 3 px tall in a 8 × 8 grid, with a light sill
        const wx = x % 8;
        const wy = y % 8;
        // subtle enough that the same texture on flat roofs reads as concrete, not windows
        if (wx >= 2 && wx < 6 && wy >= 2 && wy < 5) c = shade(hex, -0.2);
        else if (wx >= 2 && wx < 6 && wy === 5) c = shade(hex, 0.18);
      }
      const i = (y * size + x) * 4;
      data[i] = c[0];
      data[i + 1] = c[1];
      data[i + 2] = c[2];
      data[i + 3] = 255;
    }
  }
  return { width: size, height: size, data };
}

const patternId: ExpressionSpecification = ["concat", "win:", ["get", "w"], ":", ["coalesce", ["get", "c"], FALLBACK]];

/**
 * Create the window textures these features need before they are handed to the map. A texture
 * added later (on "styleimagemissing") can leave some buildings undrawn until the data is reset.
 */
export function ensureWindowImages(map: MapLibre, features: { properties: { w?: string; c?: string } }[]) {
  for (const f of features) {
    const w = f.properties.w;
    if (!w) continue;
    const c = f.properties.c ?? FALLBACK;
    const id = `win:${w}:${c}`;
    if (!map.hasImage(id) && /^#[0-9A-Fa-f]{6}$/.test(c)) map.addImage(id, windowTile(w, c));
  }
}

/* ---------- basemap colours (realistic view) ---------- */

const GROUND = "#EEE6D8";
const WATER = "#9CC9D2";
const GREEN = "#D3E0C2";
let originals: Record<string, unknown> | null = null;

function basemapLayers(map: MapLibre) {
  return (map.getStyle().layers ?? []).filter((l) => l.type === "fill" || l.type === "background");
}

function tintBasemap(map: MapLibre, on: boolean) {
  const layers = basemapLayers(map);
  if (!originals) {
    originals = {};
    for (const l of layers) {
      const prop = l.type === "background" ? "background-color" : "fill-color";
      originals[l.id] = map.getPaintProperty(l.id, prop);
    }
  }
  for (const l of layers) {
    const prop = l.type === "background" ? "background-color" : "fill-color";
    let colour: unknown = originals[l.id];
    if (on) {
      if (l.type === "background") colour = GROUND;
      else if (/water|ocean|sea/i.test(l.id)) colour = WATER;
      else if (/park|grass|wood|forest|green|garden|golf|pitch|cemetery/i.test(l.id)) colour = GREEN;
    }
    if (colour !== undefined) map.setPaintProperty(l.id, prop, colour as string);
  }
}

/* ---------- public API ---------- */

/** Add the buildings source and both layers to a loaded map. Call once, inside map.on("load"). */
export function addBuildingLayers(map: MapLibre, view: BuildingView) {
  if (map.getLayer("building")) map.setLayoutProperty("building", "visibility", "none");
  map.addSource(SOURCE, { type: "geojson", data: { type: "FeatureCollection", features: [] }, promoteId: "id" });
  map.on("styleimagemissing", (e) => {
    const m = /^win:([gs]):(#[0-9A-Fa-f]{6})$/.exec(e.id);
    if (m && !map.hasImage(e.id)) map.addImage(e.id, windowTile(m[1], m[2]));
  });
  map.addLayer({
    id: BASE_LAYER,
    type: "fill-extrusion",
    source: SOURCE,
    paint: {
      "fill-extrusion-color": realisticColour,
      "fill-extrusion-height": ["get", "h"],
      "fill-extrusion-base": ["coalesce", ["get", "mh"], 0],
      "fill-extrusion-opacity": 0.96,
      "fill-extrusion-vertical-gradient": true,
    },
  });
  map.addLayer({
    id: WINDOW_LAYER,
    type: "fill-extrusion",
    source: SOURCE,
    filter: ["has", "w"],
    paint: {
      "fill-extrusion-pattern": patternId,
      "fill-extrusion-height": ["get", "h"],
      "fill-extrusion-base": ["coalesce", ["get", "mh"], 0],
      "fill-extrusion-opacity": 0.96,
      "fill-extrusion-vertical-gradient": true,
    },
  });
  setBuildingView(map, view, []);
}

/**
 * Switch view. `highlighted` are feature ids drawn from the plain layer (so selection and hover
 * colours show even on textured buildings).
 */
export function setBuildingView(map: MapLibre, view: BuildingView, highlighted: string[]) {
  if (!map.getLayer(BASE_LAYER)) return;
  const realistic = view === "realistic";
  map.setPaintProperty(BASE_LAYER, "fill-extrusion-color", realistic ? realisticColour : dataColour);
  map.setLayoutProperty(WINDOW_LAYER, "visibility", realistic ? "visible" : "none");
  setHighlighted(map, view, highlighted);
  tintBasemap(map, realistic);
  map.setLight(
    realistic
      ? { anchor: "map", position: [1.15, 230, 35], color: "#FFF1DC", intensity: 0.42 }
      : { anchor: "map", position: [1.3, 210, 40], color: "#ffffff", intensity: 0.32 },
  );
}

/** Textured buildings that are selected or hovered are drawn plain, in the highlight colour. */
export function setHighlighted(map: MapLibre, view: BuildingView, ids: string[]) {
  if (!map.getLayer(BASE_LAYER)) return;
  if (view !== "realistic") {
    map.setFilter(BASE_LAYER, null);
    return;
  }
  const lit: ExpressionSpecification = ["in", ["get", "id"], ["literal", ids]];
  map.setFilter(BASE_LAYER, ["any", ["!", ["has", "w"]], lit] as FilterSpecification);
  map.setFilter(WINDOW_LAYER, ["all", ["has", "w"], ["!", lit]] as FilterSpecification);
}

export function setSky(map: MapLibre) {
  map.setSky({
    "sky-color": "#D7E4F0",
    "horizon-color": "#F6F1E8",
    "fog-color": "#F6F1E8",
    "sky-horizon-blend": 0.7,
    "horizon-fog-blend": 0.7,
    "fog-ground-blend": 0.3,
  });
}
