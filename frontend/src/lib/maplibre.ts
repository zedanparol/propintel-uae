/* One place to import MapLibre from, so the worker URL is always set first.
   MapLibre 6 loads its tile worker from a URL next to its own module, which Turbopack rewrites;
   scripts/copy-maplibre-worker.mjs copies the worker into public/vendor before dev and build. */

import { setWorkerUrl } from "maplibre-gl";

// NEXT_PUBLIC_BASE_PATH is "/propintel-uae" on GitHub Pages and empty everywhere else.
setWorkerUrl(`${process.env.NEXT_PUBLIC_BASE_PATH ?? ""}/vendor/maplibre-gl-worker.mjs`);

export * from "maplibre-gl";

/** Light basemap with no key (OpenFreeMap, OpenStreetMap data). */
export const BASEMAP = "https://tiles.openfreemap.org/styles/positron";
