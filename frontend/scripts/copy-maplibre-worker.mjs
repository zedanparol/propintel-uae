// MapLibre 6 loads its tile worker from a URL next to its own module, which bundlers rewrite.
// Copy the self-contained worker into public/ so the map can point at a stable URL
// (setWorkerUrl("/vendor/maplibre-gl-worker.mjs")). Runs before dev and build.
import { copyFileSync, mkdirSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";

const require = createRequire(import.meta.url);
const dist = path.dirname(require.resolve("maplibre-gl/package.json"));
mkdirSync("public/vendor", { recursive: true });
copyFileSync(path.join(dist, "dist", "maplibre-gl-worker.mjs"), "public/vendor/maplibre-gl-worker.mjs");
