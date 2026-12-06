/* PropIntel UAE · 3D property map prototype.
   Buildings: Overture Maps (ODbL), exported by backend/app/maps/export_buildings.py into data/.
   Records: DLD sales and rents linked by building name (data/records), when imported.
   Every figure is labelled: DLD record, calculated, estimate, or Demo data. */
"use strict";

const DATA = "data";
const MIN_ZOOM = 13;
const MAX_CELLS = 64;
const REDUCED = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const COLORS = {
  // Light massing model: pearl to stone by how well the height is known; sand = DLD records; navy = selected.
  published: "#fbf8f2",
  estimated: "#e6dccb",
  grid: "#d3c8b6",
  unknown: "#b9bfc9",
  records: "#c9a46a",
  hover: "#9fb4cf",
  selected: "#1e3a5f",
};
const BASIS = {
  p: ["Published height", "estimate", "As published in the Overture building data."],
  e: ["Estimated from floors", "estimate", "Floors × 3.2 m. An estimate, not a measurement."],
  g: [
    "Estimated from 100 m grid",
    "estimate",
    "No height in the building data, so this is the average building height of its ~90 m grid cell in 2018 (GHSL, European Commission JRC, satellite-modelled). A neighbourhood estimate, not this building's measured height.",
  ],
  u: ["Height unknown", "estimate", "No height or floor count in the source; drawn at 6 m."],
};
const aed = new Intl.NumberFormat("en-AE", { maximumFractionDigits: 0 });
const num1 = new Intl.NumberFormat("en-AE", { maximumFractionDigits: 1 });

const state = {
  index: null,
  names: [],
  cells: new Map(), // key -> features
  records: new Map(), // key -> {buildingId: record}
  pending: new Map(), // key -> Promise
  visibleKeys: [],
  hoverId: null,
  selectedId: null,
  selectedIds: [], // every drawn feature of the selected building (towers are drawn part by part)
  selected: null, // {id, props, cell}
  demo: false,
};

const $ = (id) => document.getElementById(id);
const esc = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

const map = new maplibregl.Map({
  container: "map",
  style: "https://tiles.openfreemap.org/styles/positron",
  center: [55.1386, 25.0805], // Dubai Marina
  zoom: 15.4,
  pitch: 62,
  bearing: -28,
  maxPitch: 80,
  hash: true,
  attributionControl: false,
});
map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), "bottom-right");

function cellKeyOf(lon, lat) {
  const d = state.index.cell_deg;
  return `${Math.floor(lon / d)}_${Math.floor(lat / d)}`;
}

async function getJSON(path) {
  const res = await fetch(`${DATA}/${path}`);
  if (!res.ok) throw new Error(`${path}: ${res.status}`);
  return res.json();
}

function loadCell(key) {
  if (state.cells.has(key)) return Promise.resolve();
  if (state.pending.has(key)) return state.pending.get(key);
  const p = getJSON(`cells/${key}.json`)
    .then((fc) => state.cells.set(key, fc.features))
    .catch(() => state.cells.set(key, []))
    .finally(() => state.pending.delete(key));
  state.pending.set(key, p);
  return p;
}

async function loadRecords(key) {
  if (state.records.has(key)) return state.records.get(key);
  const info = state.index.cells[key];
  let recs = {};
  if (info && info.records > 0) {
    try {
      recs = await getJSON(`records/${key}.json`);
    } catch {
      recs = {};
    }
  }
  state.records.set(key, recs);
  return recs;
}

function visibleCellKeys() {
  const b = map.getBounds();
  const c = map.getCenter();
  return Object.entries(state.index.cells)
    .filter(([, v]) => v.bounds[2] >= b.getWest() && v.bounds[0] <= b.getEast() && v.bounds[3] >= b.getSouth() && v.bounds[1] <= b.getNorth())
    .map(([k, v]) => [k, Math.hypot((v.bounds[0] + v.bounds[2]) / 2 - c.lng, (v.bounds[1] + v.bounds[3]) / 2 - c.lat)])
    .sort((a, b2) => a[1] - b2[1])
    .slice(0, MAX_CELLS)
    .map(([k]) => k);
}

let refreshToken = 0;
async function refresh() {
  if (!state.index) return;
  const status = $("status");
  if (map.getZoom() < MIN_ZOOM) {
    status.textContent = `Zoom in to see buildings (${aed.format(state.index.buildings)} in Dubai).`;
    map.getSource("buildings").setData({ type: "FeatureCollection", features: [] });
    state.visibleKeys = [];
    return;
  }
  const token = ++refreshToken;
  const keys = visibleCellKeys();
  await Promise.all(keys.map(loadCell));
  if (token !== refreshToken) return;
  state.visibleKeys = keys;
  const features = keys.flatMap((k) => state.cells.get(k) || []);
  map.getSource("buildings").setData({ type: "FeatureCollection", features });
  markSelected(true);
  const shown = features.length;
  status.textContent = `${aed.format(shown)} buildings in view · ${aed.format(state.index.buildings)} in Dubai`;
}

map.on("load", async () => {
  if (map.getLayer("building")) map.setLayoutProperty("building", "visibility", "none");
  map.setLight({ anchor: "map", position: [1.3, 210, 40], color: "#ffffff", intensity: 0.32 });
  if (map.setSky) {
    map.setSky({
      "sky-color": "#dfe7f1",
      "horizon-color": "#f6f3ee",
      "fog-color": "#f6f3ee",
      "sky-horizon-blend": 0.7,
      "horizon-fog-blend": 0.7,
      "fog-ground-blend": 0.3,
    });
  }
  map.addSource("buildings", { type: "geojson", data: { type: "FeatureCollection", features: [] }, promoteId: "id" });
  map.addLayer({
    id: "buildings-3d",
    type: "fill-extrusion",
    source: "buildings",
    paint: {
      "fill-extrusion-color": [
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
      ],
      "fill-extrusion-height": ["get", "h"],
      "fill-extrusion-base": ["coalesce", ["get", "mh"], 0],
      "fill-extrusion-opacity": 0.94,
      "fill-extrusion-vertical-gradient": true,
    },
  });

  try {
    state.index = await getJSON("index.json");
  } catch (e) {
    $("status").textContent = "Building data not found: run backend/app/maps/export_buildings.py first.";
    return;
  }
  renderCredits();
  refresh();
  getJSON("names.json").then((n) => (state.names = n)).catch(() => {});
});

map.on("moveend", refresh);

map.on("mousemove", "buildings-3d", (e) => {
  const id = e.features[0]?.id;
  if (id === state.hoverId) return;
  if (state.hoverId) map.setFeatureState({ source: "buildings", id: state.hoverId }, { hover: false });
  state.hoverId = id;
  if (id) map.setFeatureState({ source: "buildings", id }, { hover: true });
  map.getCanvas().style.cursor = "pointer";
});
map.on("mouseleave", "buildings-3d", () => {
  if (state.hoverId) map.setFeatureState({ source: "buildings", id: state.hoverId }, { hover: false });
  state.hoverId = null;
  map.getCanvas().style.cursor = "";
});
map.on("click", "buildings-3d", (e) => {
  const f = e.features[0];
  if (f) select(f.id, f.properties, e.lngLat);
});

/* Tall buildings need the camera further back to be seen whole. */
function zoomFor(height) {
  return Math.min(17, Math.max(14.9, 17.4 - 0.5 * Math.log2(Math.max(height || 20, 20) / 25)));
}

function moveTo(center, zoom) {
  // Keep the building in the part of the map the side panel does not cover (desktop only).
  const wide = window.innerWidth > 720;
  const padding = { top: 60, bottom: 40, left: 20, right: wide ? Math.min(440, window.innerWidth * 0.5) : 20 };
  const opts = { center, zoom, pitch: 58, padding, essential: true };
  if (REDUCED) map.jumpTo(opts);
  else map.flyTo({ ...opts, speed: 0.9, curve: 1.3 });
}

function partsOf(props) {
  const owner = props.pid || props.id;
  const ids = state.visibleKeys
    .flatMap((k) => state.cells.get(k) || [])
    .filter((f) => f.properties.id === owner || f.properties.pid === owner)
    .map((f) => f.properties.id);
  return ids.length ? ids : [props.id];
}

function markSelected(on) {
  for (const id of state.selectedIds) map.setFeatureState({ source: "buildings", id }, { selected: on });
}

async function select(id, props, lngLat) {
  markSelected(false);
  state.selectedId = id;
  state.selectedIds = partsOf(props);
  markSelected(true);
  const key = cellKeyOf(lngLat.lng, lngLat.lat);
  state.selected = { id, props, key, lngLat };
  moveTo([lngLat.lng, lngLat.lat], zoomFor(props.h));
  const recs = await loadRecords(key);
  // A tower drawn from its parts: records belong to the whole building (pid).
  if (state.selectedId === id) renderPanel(props, recs[props.pid || id] || null);
}

function closePanel() {
  $("panel").hidden = true;
  markSelected(false);
  state.selectedId = null;
  state.selectedIds = [];
  state.selected = null;
}
$("close").addEventListener("click", closePanel);
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") closePanel();
});
$("demo").addEventListener("change", (e) => {
  state.demo = e.target.checked;
  if (state.selected) {
    const recs = state.records.get(state.selected.key) || {};
    renderPanel(state.selected.props, recs[state.selected.props.pid || state.selected.id] || null);
  }
});

/* ---------- Panel ---------- */

function fact(value, label) {
  return `<div class="fact"><b>${value}</b><span>${label}</span></div>`;
}

function renderPanel(p, rec) {
  const basis = BASIS[p.b] || BASIS.u;
  const name = p.n || p.na || "Unnamed building";
  const html = [];
  html.push(`<h1>${esc(name)}</h1>`);
  if (p.na && p.n) html.push(`<div class="ar" lang="ar">${esc(p.na)}</div>`);
  html.push(
    `<p class="sub">Overture id ${esc(String(p.pid || p.id).slice(0, 8))}…${p.pid ? " · tower shown part by part; height is this part's" : ""}</p>`
  );
  html.push(
    `<div class="facts">${fact(`${num1.format(p.h)} m`, `${basis[0]}`)}${fact(p.f ?? "—", "Floors")}${fact(
      p.b === "p" ? "Published" : p.b === "e" || p.b === "g" ? "Estimate" : "Unknown",
      "Height basis"
    )}</div>`
  );
  html.push(`<p class="note">${basis[2]}</p>`);

  if (state.demo) html.push(demoSections(p));
  else {
    html.push(
      `<div class="section"><h2>Availability</h2><p class="note">No licensed listings source, so whether flats are available now is not shown. Listing portals such as Bayut offer no public feed, and asking prices are never shown as sale prices.</p></div>`
    );
    html.push(recordsSection(rec));
  }
  html.push(
    `<p class="provenance">Buildings: ${esc(state.index.buildings_version)} (ODbL). Records: Dubai Land Department via Dubai Data, linked ${esc(
      state.index.records.method
    )}. Independent product; not affiliated with or endorsed by DLD.</p>`
  );
  $("panel-body").innerHTML = html.join("");
  $("panel").hidden = false;
}

function recordsSection(rec) {
  const status = state.index.records.status;
  if (status !== "loaded") {
    return `<div class="section"><h2>Registered sales and rents</h2><p class="note">DLD records are not loaded yet. Once the Dubai Data files are imported, registered sales and rents linked to this building appear here. Switch on <b>Demo data</b> to preview the layout.</p></div>`;
  }
  if (!rec) {
    return `<div class="section"><h2>Registered sales and rents</h2><p class="note">No DLD records are linked to this building. A link needs an exact match of a unique building name, so many buildings stay unlinked rather than risk a wrong match.</p></div>`;
  }
  const parts = [`<div class="section"><h2>Registered sales <span class="pill record">DLD record</span></h2>`];
  if (rec.median_price_per_sqft_recent != null) {
    parts.push(
      `<div class="headline"><b>AED ${aed.format(rec.median_price_per_sqft_recent)}</b><span>median per sq ft <span class="pill calc">calculated</span></span></div><p class="note">${esc(
        rec.median_window
      )}; ${aed.format(rec.market_sales_count)} market sales of ${aed.format(rec.sales_count)} registered transactions.</p>`
    );
  }
  parts.push(`<div class="cards">`);
  for (const s of rec.sales) {
    parts.push(
      `<div class="card${s.flagged ? " flagged" : ""}"><span class="price">AED ${s.amount_aed != null ? aed.format(s.amount_aed) : "—"}</span><span class="date">${esc(
        s.date
      )}</span><span class="meta">${esc(s.type || "")} · ${esc(s.procedure || "")} · ${esc(s.rooms || "rooms n/a")} · ${
        s.size_sqft != null ? aed.format(s.size_sqft) + " sq ft" : "size n/a"
      }${s.price_per_sqft != null ? " · AED " + aed.format(s.price_per_sqft) + "/sq ft" : ""}${s.flagged ? " · flagged as suspicious" : ""}</span></div>`
    );
  }
  parts.push(`</div></div>`);
  if (rec.rents) {
    const r = rec.rents;
    parts.push(
      `<div class="section"><h2>Rents, whole project <span class="pill record">DLD record</span></h2><p class="note">${esc(r.level)}. ${aed.format(
        r.contracts
      )} contracts, ${esc(r.period)}.</p><table class="rents"><thead><tr><th>Bedrooms</th><th>Median annual rent</th><th>Contracts</th></tr></thead><tbody>${r.median_annual_rent_by_bedrooms
        .map((x) => `<tr><td>${x.bedrooms === 0 ? "Studio" : x.bedrooms}</td><td>AED ${aed.format(x.median_aed)} <span class="pill calc">calculated</span></td><td>${x.contracts}</td></tr>`)
        .join("")}</tbody></table></div>`
    );
  }
  return parts.join("");
}

/* Demo data: deterministic, clearly labelled, never mixed with real records. */
function seeded(str) {
  let h = 2166136261;
  for (const c of String(str)) h = Math.imul(h ^ c.charCodeAt(0), 16777619);
  return () => ((h = Math.imul(h ^ (h >>> 15), 2246822507) ^ Math.imul(h ^ (h >>> 13), 3266489909)) >>> 0) / 4294967296;
}

function demoSections(p) {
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
  const available = Math.floor(rnd() * 5);
  return [
    `<div class="demo-banner"><span class="pill demo">Demo data</span> Made-up figures to preview the layout. They are not real records or listings.</div>`,
    `<div class="section"><h2>Availability <span class="pill demo">Demo data</span></h2><div class="headline"><b>${available}</b><span>of ${units} units listed (made up)</span></div></div>`,
    `<div class="section"><h2>Registered sales <span class="pill demo">Demo data</span></h2><div class="headline"><b>AED ${aed.format(
      base
    )}</b><span>median per sq ft (made up)</span></div><div class="cards">${sales
      .map(
        (s) =>
          `<div class="card"><span class="price">AED ${aed.format(s.price)}</span><span class="date">${s.date}</span><span class="meta">Sales · ${s.rooms} · ${aed.format(
            s.size
          )} sq ft · AED ${aed.format(s.ppsf)}/sq ft · <b>Demo data</b></span></div>`
      )
      .join("")}</div></div>`,
    `<div class="section"><h2>Rents <span class="pill demo">Demo data</span></h2><table class="rents"><thead><tr><th>Bedrooms</th><th>Median annual rent</th></tr></thead><tbody>${rooms
      .map((r, i) => `<tr><td>${r}</td><td>AED ${aed.format((45000 + i * 38000) * (0.8 + rnd() * 0.5))} <b>(Demo data)</b></td></tr>`)
      .join("")}</tbody></table></div>`,
  ].join("");
}

/* ---------- Search ---------- */

let active = -1;
let matches = [];
$("q").addEventListener("input", (e) => {
  const q = e.target.value.trim().toLowerCase();
  const list = $("results");
  if (q.length < 2) {
    list.hidden = true;
    return;
  }
  matches = state.names.filter((n) => (n[1] || "").toLowerCase().includes(q) || (n[2] || "").includes(q)).slice(0, 8);
  active = -1;
  list.innerHTML = matches.length
    ? matches.map((n, i) => `<li><button role="option" data-i="${i}">${esc(n[1] || n[2])}<small>${num1.format(n[5])} m</small></button></li>`).join("")
    : `<li><button disabled>No named building matches</button></li>`;
  list.hidden = false;
});
$("q").addEventListener("keydown", (e) => {
  const buttons = [...$("results").querySelectorAll("button[data-i]")];
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    active = (active + (e.key === "ArrowDown" ? 1 : -1) + buttons.length) % buttons.length;
    buttons.forEach((b, i) => b.setAttribute("aria-selected", i === active));
  } else if (e.key === "Enter" && buttons.length) {
    goTo(matches[Math.max(active, 0)]);
  }
});
$("results").addEventListener("click", (e) => {
  const b = e.target.closest("button[data-i]");
  if (b) goTo(matches[Number(b.dataset.i)]);
});

function goTo(n) {
  $("results").hidden = true;
  $("q").value = n[1] || n[2];
  const [id, en, ar, lon, lat, h] = n;
  map.once("idle", () => {
    const key = cellKeyOf(lon, lat);
    const f = (state.cells.get(key) || [])
      .filter((x) => x.properties.id === id || x.properties.pid === id)
      .sort((a, b) => b.properties.h - a.properties.h)[0];
    select(f ? f.properties.id : id, f ? f.properties : { id, n: en, na: ar, h, b: "u" }, { lng: lon, lat });
  });
  moveTo([lon, lat], zoomFor(h));
}

function renderCredits() {
  $("credits").textContent = [...state.index.credits, "Records: Dubai Land Department via Dubai Data (when imported)"].join(" · ");
}
