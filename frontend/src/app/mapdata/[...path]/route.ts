/* Development-only bridge: serves the exported 3D-map cells (ODbL buildings) from
   prototypes/property-map/data, which backend/app/maps/export_buildings.py writes. In
   production these files move to the API or a CDN. Only .json files inside that folder. */
import { readFile } from "node:fs/promises";
import path from "node:path";

const ROOT = path.resolve(process.cwd(), "..", "prototypes", "property-map", "data");

export async function GET(_req: Request, ctx: RouteContext<"/mapdata/[...path]">) {
  const { path: parts } = await ctx.params;
  const target = path.resolve(ROOT, ...parts);
  if (!target.startsWith(ROOT + path.sep) || !target.endsWith(".json")) {
    return new Response("Not found", { status: 404 });
  }
  try {
    const body = await readFile(target);
    return new Response(body, {
      // The export overwrites these files in place, so the browser must always revalidate.
      headers: { "content-type": "application/json", "cache-control": "no-cache" },
    });
  } catch {
    return new Response("Not found", { status: 404 });
  }
}
