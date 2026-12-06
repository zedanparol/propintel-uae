# Overnight report: 6 December 2026

This report covers the work done while you were away. Everything below was run and checked;
nothing has been committed to git.

## 1. Code review of the ingestion pipeline: 58 findings, fixed

The review covered the code written earlier this week: the large-file engine, Dubai Data
layouts, the new pipelines, the inbox, the database models and the docs. It ran with seven
reviewers. Before the previous session ended, two independent skeptics had checked 28 of the
58 findings; I triaged the other 30 myself. All real problems are fixed:

- **Crash bugs.**
  - A truncated download or a damaged file used to crash the whole inbox. It now fails with a
    report and a `.not-imported.txt` note, and the other files carry on.
  - Party counts above 32,767 and out-of-range ids crashed a run. They are now reported as
    unreadable and left empty.
  - `.env.example` made every command crash once it was copied to `.env`
    (`ALLOWED_ORIGINS`). Fixed, and a test now loads it.
- **Data integrity.**
  - Rows that share a transaction or contract number but differ used to be deleted. They are now
    **kept**: the first keeps its id, the later ones get `#2`, `#3` and are flagged, so they are
    excluded from statistics but stay available for review. Exact duplicates are still removed.
  - The outlier check used to compare a small segment with every year and every area together,
    which wrongly flagged older prices. It now falls back step by step: same type and year, then
    type and year. Rows no level can judge are not flagged, and are counted.
  - Rents now reject placeholder start dates (1900, 2099), the same way sales do.
  - A DLD sale-index month published twice used to be blended into one row. It is now
    de-duplicated first.
  - A decimal comma in the CPI ("113,44") used to be read as 11344. It is now left empty and
    reported.
  - Unreadable weights, ids and line numbers are now reported instead of disappearing silently.
- **Provenance.**
  - A file whose columns belong to another source (for example a DLD portal file imported as
    Dubai Data) is now **refused before anything is recorded**, so the wrong licence is never
    written.
  - The same file given twice is refused.
  - Each Dubai Data import now records its dataset page as the source URL. This link is what the
    attribution must point to.
  - Inbox imports record the file's modification time as the retrieval time, and say so.
- **Reports.**
  - Constant settings, such as the 28-day minimum, are no longer multiplied by the number of
    chunks.
  - Samples from multi-part files name the part they came from.
  - A crash part-way through a run no longer leaves a half-written `cleaned.parquet`.
- **Inbox.**
  - Year-suffixed names (`sales_2026.csv`) are no longer taken for part numbers.
  - A part that is still downloading (`_0002` without `_0001`) waits.
  - Legacy `.xls` is refused clearly; save as `.xlsx`.
- **Models.**
  - A dataset version can now span several files (new `dataset_version_files` table).
  - Projects are unique per version.
  - CPI fields were added.
  - The migration was regenerated: 25 tables.
- **Docs.**
  - `docs/data-sources.md` said the licence and the file list were seen on "every" Dubai Data
    page; they were seen on one. It now says exactly what was checked.
  - The licence summary now covers every clause and quotes clause 3.2.2, the one about using
    their name. That clause seems to conflict with the attribution clause, which needs a decision
    before launch.
  - Developer names may count as "private-entity data" under the licence, which also needs a
    decision before launch.

**Tests: 139 pass at the end of the night (134 after the review fixes, plus 5 map and API tests); the 4 database tests are skipped while Docker is parked.**

## 2. The 3D property map you asked for

Prototype: `prototypes/property-map/`. Plan and constraints: `docs/3d-property-map-plan.md`.
Screenshots: `docs/screenshots/property-map-*.jpg` (light mode, after the afternoon update).

- **What it does.**
  - Shows all **492,192 Dubai buildings** in 3D, with smooth fly-to and search across the 8,289
    named buildings.
  - Clicking a building opens a listing-style side panel with name (English and Arabic), height,
    floors, availability and registered sales and rents.
  - A **Demo data** switch fills the panel with made-up figures, each marked "Demo data", so you
    can judge the design now.
- **Building data.** Building outlines come from Overture Maps (release 2026-11-18.0, licence
  ODbL), downloaded through its official tool. They are kept in the raw store with provenance and
  cleaned with a validation report.
- **Heights are honest.** Each building is coloured by how its height is known: published (0.9% of
  buildings), estimated from floor count (4.9%), or unknown (94%, drawn at 6 m in grey). A guessed
  height is never shown as a measurement.
- **What I did not do, and why.**
  - Scraping Google Maps, satellite or Street View imagery, or building 3D models from it, is
    explicitly forbidden by Google's terms ("don't ... build 3D or terrain models").
  - Scraping Bayut is also out: no public feed exists, and asking prices must not be shown as sale
    prices.
  - So "flats available now" shows "no licensed listings source". Registered DLD sales and
    project-level rents appear automatically once you import the Dubai Data files, linked by exact,
    unique building name.
- **"Looks like real life."** That needs Google Photorealistic 3D Tiles, which needs your Google
  Cloud API key and billing. With a key it can be added as a display-only layer.
- **To view it.**
  1. Run `backend/.venv/Scripts/python.exe -m http.server 8765 --directory prototypes/property-map`
     from the project folder.
  2. Open http://localhost:8765.

## 3. Still waiting on you

1. **Download the Dubai Data CSVs into `data/inbox`** (links in `docs/data-sources.md`), then run
   `propintel ingest-inbox`. The map then shows real sales and rents per building.
2. **Optional: a Google Map Tiles API key**, for the photorealistic layer.
3. **Decisions before a public launch:**
   - the licence attribution versus the "do not use our name" clause;
   - whether developer names may be shown;
   - a GeoDubai request for community boundaries.

## 4. Done after the first draft of this report (07:30 to 08:00)

- **Real tower shapes.** Overture's building parts are downloaded, 1,552 parts with provenance.
  516 towers, the Burj Khalifa among them, are now drawn part by part at their published
  heights. See `docs/screenshots/property-map-downtown.jpg`.
- **Design-plan blockers fixed** (`docs/design-plan.md`, section 12b):
  - three hero variants behind a picker, with the build stopping for your choice;
  - a table alternative for the agent graph;
  - the brief's valuation wording ("Potentially undervalued / Fairly priced / Potentially
    overpriced") with its range qualifier.
- **Buildings API.** `GET /api/v1/buildings/{id}` and `GET /api/v1/buildings/search?q=` read the
  cleaned files directly, so they work without a database. Both are tested.
- **Bug found and fixed.** The record linker read the run status from the wrong place, so DLD
  sales would never have appeared on the map. It is fixed, and a test now links synthetic sales
  to a building end to end.

## 5. Next steps (for the automatic continuation)

**Note to the scheduled run:** the three steps listed in your prompt are already done (see
section 4): building parts, the design-plan blockers and the buildings API. Do not redo them.
Start with the data/inbox check from your prompt. Then:

1. **Dubai Data files, if any are in `data/inbox`.**
   - Import them and confirm the real CSV headers.
   - Fix pipeline problems the validation reports show, without guessing layouts.
   - Re-export the map with `python -m app.maps.export_buildings <buildings cleaned.parquet>
     ../prototypes/property-map/data <building_parts cleaned.parquet>`, run from `backend`, so
     DLD records appear.
2. **Heights for the 94% of buildings drawn at 6 m.** First check the JRC GHSL built-height
   grid: its licence (expected CC BY 4.0) and download URL from the official JRC pages. Add it
   only if both are confirmed, and only as an "estimated" basis, never "published". If either
   cannot be confirmed in 3 tries, skip this step and say so.
3. **Phase 3 groundwork that needs no real data.** Write `docs/phase-3-plan.md`, covering the
   analytics endpoints, valuation-model features and time-aware validation design. List what
   real data each part needs. Do not train or evaluate a model on synthetic data and present
   the result as real.

## Automatic continuation

A one-time scheduled task, "PropIntel UAE: continue the build after the usage reset", runs
at **13:00 today**. It reads this report and carries on with the remaining steps, and
appends its own section here.

Two things to know:

- The app did **not** save this session's bypass permissions with the task. Its run may pause for
  approvals until you open the task under "Scheduled" in the sidebar and set its permission mode.
- It runs only while the Claude desktop app is open and the computer is awake.

## Afternoon update (15:45 to 16:30)

The scheduled 13:00 run started but changed nothing; it most likely stopped at a permission
prompt. On your "continue", I did its steps here.

- **Inbox:** still empty, so no DLD data yet.
- **Estimated heights for most of Dubai:**
  - Source: the European Commission JRC's GHSL building-height grid (GHS-BUILT-H R2023A, 2018,
    about 90 m cells, CC BY 4.0). The licence is confirmed from its `copyright.txt`, and the
    variable from the official data package: ANBH is built volume divided by built surface, the
    average building height in the cell.
  - Result: **346,243 buildings** that had no height now have one, labelled "estimated from
    100 m grid".
  - 117,399 remain unknown: cells averaging under 3 m carry too little signal.
  - The grid is only a neighbourhood average, so it never overrides a published height or a
    floor count. The panel says so.
- **Light mode, as the brief requires.** The map was dark, but the brief requires light mode
  throughout. It now uses the pearl and sand system with a Gulf navy accent, on the OpenFreeMap
  Positron base. A selected building, including every part of a tower, is shown in navy. The
  camera backs off for tall buildings and keeps the building clear of the side panel.
- **Phase 3 plan:** `docs/phase-3-plan.md` covers the analytics definitions, the valuation model
  (features without future leakage, quarterly time folds, conformal intervals shown only when
  their measured coverage holds, SHAP) and the CPI series. It also lists the real data each part
  needs. Nothing from synthetic data will be reported as a result.
- **Tests:** 140 pass, 4 skipped (database).

## Evening: Phase 3 started

The details are in the status section of `docs/phase-3-plan.md`.

- **Built:**
  - market analytics endpoints;
  - leakage-safe features;
  - time-ordered folds and conformal intervals;
  - training of the three required models (`propintel train-valuation`);
  - the valuation predict endpoint;
  - CPI endpoints.
- **Real data:** the CPI endpoints already serve the real World Bank UAE CPI. Everything else
  says "unavailable" until the DLD files are imported.
- **Model figures:** no model metric has been produced or reported. Tests train only on
  synthetic data, and those models are marked demo, are never used by the API, and their model
  card says so.
- **Tests:** 148 pass, 4 skipped (database).

## Night: Phase 4 (AI property analyst)

The plan and status are in `docs/phase-4-plan.md`.

- **The agents:** five, plus understand, plan, validate, resolve, report and store steps, in
  LangGraph. Every figure in an answer comes from a tool and is labelled as one of: record,
  model estimate, calculation, assumption, or AI interpretation. A sentence with a number the
  evidence does not support is removed.
- **Offline mode:** without an OpenAI key, it runs deterministically. The parser handles the
  brief's six example questions, and refuses off-topic ones such as bitcoin. Example: "AED
  1.4 million with rent of AED 90,000" gives a 6.43% gross yield, a 5.80% net yield and
  AED 6,769 a month before financing. Each figure is labelled, and the defaults it uses are
  listed as assumptions.
- **Tests:** 156 pass, 4 skipped (database).

## Late evening: Phase 5 (frontend) started

- **Hero chosen: Real city.** You picked it from three variants. It is now the landing page at
  `/` (`frontend/src/components/hero/`). The prototype pages and the three.js packages were removed.
- **Landing page sections**, all checked in the browser at desktop and phone widths:
  - Market ledger: sortable community table. It shows Demo data, labelled, until the DLD import.
  - Yield calculator: inputs are labelled "Your assumption". Results come only from the backend
    finance engine (`POST /api/v1/investment/analyse`) and show their formulas. If the API is not
    running, the page says the calculator is unavailable instead of showing numbers. Tested with a
    cash purchase and with a 1,000,000 AED loan.
  - AI analyst: the eleven steps of the LangGraph run, as a table, matching `graph.py`.
  - Data: the four pipeline stages plus each source with its licence and status. DLD sales say
    "Not imported yet" until real data arrives.
  - Footer with the disclaimer and licence credits.
- **Fixes along the way:**
  - MapLibre 6's tile worker did not load under Turbopack. It is now copied to `public/vendor` before dev and build.
  - Next 16 `cacheComponents` rejects `export const dynamic`, so the uncached data fetch sits inside Suspense instead.
- **Checks:** `tsc` and `eslint` are clean, and `npm run build` succeeds (`/` is partially prerendered).
  The console was clean on fresh loads.
- **Run it:** the launch configs `frontend` (port 3000) and `api` (port 8000) are in
  `Real Estate Uae/.claude/launch.json`.
- **Next:**
  - the application shell and pages (Overview, Investment Explorer, Market Intelligence, Inflation);
  - the AI analyst chat UI;
  - the 3D property map page at `/explore/map`;
  - the design review skills.

## Property map page (`/explore/map`)

- **What it is:** the 3D property map prototype, ported into the Next.js app as a React page.
  - Same data, colours and evidence labels.
  - Every Dubai building is shown, coloured by how well its height is known.
  - Search by building name (an accessible combobox, arrow keys and Enter).
  - Details panel: on the right on desktop, a bottom sheet on phones.
  - Demo data toggle: every made-up figure is labelled.
  - The map position is kept in the URL, so a view can be shared.
- **Links into it:**
  - The header now links to the map.
  - The hero's building card has an "Open on the property map" button.
  - It opens `/explore/map?select=<id>&at=<lon>,<lat>`, which flies to that building and selects it.
- **Checked in the browser:**
  - Searching "Burj Khalifa" selects it (828 m, 163 floors, published height).
  - Demo data on and off.
  - The hero button lands on the same building.
  - Phone layout.
  - Console clean on fresh loads.
  - `tsc`, `eslint` and `npm run build` pass.
  - Screenshot: `docs/screenshots/explore-map-burj-khalifa.jpg`.
- **Fixes:**
  - MapLibre's CSS forces `position: relative` on its container, so the map is sized from a wrapper.
  - Deep links now load the building's cell before selecting, instead of waiting for the map to go idle.
  - Panels over the map use a more opaque glass (`.glass-solid`).
- **Data quirk noticed:** some Overture entries are inconsistent. Address Boulevard shows 370 m but 5 floors.
  The page shows the source values as they are, labelled by basis.
- **Unchanged:** the old static prototype in `prototypes/property-map/` is still there, and its `data/`
  folder is what the app serves. It can be deleted once the export moves behind the API.

## Your three map requests: names, reviews, realism

1. **Names for unnamed buildings.** Only 8,255 of 492,192 buildings (1.7%) have a name in the
   building data. I downloaded three more open Overture layers: places, neighbourhoods and
   streets. All are registered in `data/raw` with their licences.
   - **Real names from places:** a building takes the name of a building-level place inside it,
     such as a hotel, mall, school or "... Tower". Shops, offices, clinics, holiday-home operators
     and community names are filtered out. This adds 2,819 real names, for 10,173 named buildings
     in total (2.1%).
   - **Descriptions for the rest:** for example "Villa · Al Barsha 2" or "Low-rise building on
     12a Street". The panel labels these as descriptions, not names.
   - **Panel additions:** where each name came from, the neighbourhood, the nearest named street,
     and the places inside, with category, website and a link.
   - **Search:** now also finds the place-derived names, marked "from a place inside".
2. **Google reviews and ratings.** Google's Maps Platform Terms (section 3.2.3) forbid
   showing Places content, including ratings and reviews, on or near a non-Google map, and forbid
   storing it. Scraping is not an option.
   - Every building has an **Open in Google Maps** button. It uses the documented Maps URLs,
     which need no key, so Google's own page shows the reviews.
   - Every listed place has a **Reviews** link of the same kind.
   - No open dataset with ratings exists for Dubai.
3. **Realistic look.** A new **Realistic** view, now the default on the map and the home page:
   - glass towers, stone and render mid-rise, cream villas, white mosques, grey industrial;
   - window textures generated in the browser;
   - sand ground, Gulf-blue water, green parks and warm sunlight.

   The **Height data** toggle brings back the evidence colours. The map states that the
   colours are illustrative.

   Photorealistic 3D, meaning Google 3D Tiles or Cesium, needs an API key and its own terms.
   None has been supplied.

**Fixes found while checking:**
- Tower parts kept a low-rise look.
- Some textured buildings were not drawn, because the textures were created too late.
- The browser cached cell files for an hour.
- A shared map link (`#zoom/lat/lng`) was lost on load in development. React mounts twice
  there, and removing the first map cleared the hash.
- A regex escape bug in my own naming patch had disabled several filters. It is caught by the
  new tests in `tests/unit/test_map_enrich.py`.

**Checks:**
- Backend: 160 passed, 4 skipped (no database), and ruff is clean.
- Frontend: `tsc`, `eslint` and `npm run build` pass.
- Browser, checked:
  - Princess Tower, with 22 places inside and a Google Maps link;
  - an unnamed Al Barsha building, described as "Low-rise building on 12a Street";
  - switching between the two views;
  - the home page hero.
- Screenshots: `docs/screenshots/explore-map-realistic-marina.jpg`, `explore-map-princess-tower-panel.jpg`,
  `explore-map-unnamed-villa.jpg` and `hero-realistic-downtown.jpg`.

## AI analyst chat page (`/analyst`)

- **What it is:** a chat page on the existing LangGraph analyst (`POST /api/v1/ai/chat`).
  - Each answer shows its status: answered, not enough data, or outside scope.
  - Every figure has a clickable citation (E1, E2, ...). The evidence panel scrolls to it and
    highlights it, showing the kind (record, calculated, estimate, assumption, interpretation),
    source, period, sample, formula and dataset version.
  - Answers also show limitations, conflicts, sentences the number check removed, and the run's
    real step trace with timings.
  - It says whether a language model was used. Today it runs offline: rules and templates, no model.
  - Example questions, Enter to send, and a permalink for every run (`/analyst?run=<id>`).
  - An honest message when the API is down.
  - The home page header and its analyst section link to it.
- **Backend bugs found by testing real questions, now fixed:**
  - The question parser only read amounts written as "AED 1,000,000". "1.8 million AED",
    "rent is 120000 a year", "650k" and "4,500 per month" (turned into an annual figure) now work.
  - "rental yield" no longer counts as the rent cue.
  - "Price", "Villa" and similar sentence openers are no longer treated as community names.
  - Inflation questions ignored "over the last 10 years" when no DLD trend existed.
    They now use the requested span: 2015 to 2025, +13.16%.
  - `/health` took about 21 s when Postgres is down, one timeout per resolved address.
    A failure is now remembered for 30 s.
  - Tests: `tests/unit/test_intent_amounts.py`.
- **Checked in the browser:**
  - the Dubai Marina yield question: 6.67% gross, 6.02% net, 8 cited figures;
  - a 10-year inflation question and an out-of-scope question;
  - citation highlighting, desktop and phone;
  - reopening a run from its link;
  - pinning evidence to an earlier answer;
  - the API-down state.
- **Checks:** backend 170 passed, 4 skipped (no database). Frontend `tsc`, `eslint` and the build
  pass. One old import-order lint note remains in the first migration file, which I did not touch.
- **Screenshots:** `docs/screenshots/analyst-answer-evidence.jpg` and `analyst-empty.jpg`.

## App pages: shell, Overview, Investment Explorer, Market Intelligence, Inflation

- **App shell** (`app/(app)/layout.tsx`): a sidebar with the design plan's groups (Market, Analyse, Data),
  and a menu drawer on phones. The AI analyst now lives inside the shell.
- **Overview** (`/overview`): the figure ledger with value, sample, kind marker and source. Below it,
  sales per quarter and the most active communities.
- **Market Intelligence** (`/market`): median price per sq ft and sales per quarter for all of Dubai
  plus up to three communities. Each community keeps its colour when others are removed. Prices
  against UAE inflation are both indexed to 100 on one axis, never two.
- **Inflation Analysis** (`/inflation`): real World Bank data, showing the CPI line, annual inflation
  (2019 to 2021 below zero) and a calculator that turns a past price into a later year's money through
  the backend. Example: AED 1,000,000 in 2015 is AED 1,131,628 in 2025.
- **Investment Explorer** (`/explore`):
  - Filters for community, budget, minimum yield and minimum sales.
  - A sortable results table and an inspector with records and calculated yield marked.
  - A comparison tray of up to three, and "Ask the analyst", which opens the analyst with the question filled in.
  - No map view: community boundaries are not imported, and the page says so.
- **Without DLD data**, every market page explains what is missing and how to import it. Each offers an
  opt-in **Preview with Demo data** (`?demo=1`), which shows a banner and a "Demo data" chip on every figure.
- **Charts:** built in SVG from the plan's validated palette.
  - 2px lines, bars up to 24px with rounded data ends, one y-axis.
  - A hover or keyboard tooltip and a "View as table" on every chart.
- **Backend:** `/market/communities` now returns a calculated gross yield per community (median of
  segment yields with enough sales and rents), its segment count and rent contracts. Tested.
- **Checked in the browser:**
  - every page;
  - the empty and demo states;
  - filters and comparison;
  - the analyst hand-off;
  - the phone layout and menu.
- **Fixed during the check:**
  - chart ticks that stopped below the data maximum;
  - the explorer's results table, too narrow at laptop width;
  - CPI reusing a community's colour;
  - the phone title bar showing the raw URL.
- **Checks:** backend 170 passed, 4 skipped. Frontend `tsc`, `eslint` and the build pass, all 9 routes.
- **Screenshots:** `docs/screenshots/app-inflation.jpg`, `app-overview-demo.jpg`, `app-market-demo.jpg` and
  `app-explorer-demo.jpg`.

## Property Valuation and PDF reports

- **Property Valuation** (`/valuation`):
  - Inputs: community (suggested from the data), type, bedrooms, ready or off-plan, size in sq ft
    or sq m, parking, and an optional asking price.
  - The result shows the model estimate, price per sq ft and the range bar with the asking price.
    It also shows reliability, comparable-sale count, model version, the data date and the main
    SHAP factors.
  - With an asking price, the price is placed below, within or above the range, with the plan's
    wording, shape and range text, never a bare "undervalued".
  - Today the API answers "No valuation model is trained yet", and the page shows the two steps
    (import, then `python -m app.cli train-valuation`) plus an opt-in Demo data preview.
  - Links: "Create a PDF report" and "Ask the analyst".
- **Reports**:
  - **Backend:** `POST /api/v1/reports/generate`, in `app/reports/gather.py` and `app/reports/pdf.py`
    (reportlab, matplotlib).
    - The A4 PDF has the brief's 13 sections: summary, property, comparable sales, valuation, rental
      analysis, gross and net yield with formulas, assumptions with their kind, the holding-period
      scenario (chart and table), market trends (community quarterly prices when imported, UAE CPI),
      risk analysis, sources, limitations, and the date and disclaimer. A disclaimer footer runs on
      every page.
    - Every figure comes from the tool that owns it. Missing sections say why, for example
      "No DLD transactions are imported yet".
    - Risk flags are rules: negative cash flow, break-even occupancy above 90%, negative leverage,
      yield below inflation, rent above the registered upper quartile, costs not entered, assumed growth.
    - A sensitivity table re-runs the finance engine with rent 10% lower, vacancy 5 points higher,
      interest 1 point higher and exit value 10% lower.
  - **Frontend** (`/reports`): a form prefilled from Valuation (`?community=&type=&beds=&size=&price=`)
    or an analyst run (`?run=`), an inline PDF preview and a Download button. Each analyst answer
    links to "Add this answer to a PDF report".
  - **CORS** now exposes `Content-Disposition`, so downloads keep their filename.
- **Tests** (`tests/unit/test_reports.py`, 5):
  - all 13 headings are in the PDF;
  - missing data is stated;
  - yields match the finance engine;
  - comparables and rents are used when imported (synthetic DLD rows);
  - the sensitivity rows and risk rules;
  - the price-signal wording.
- **Checks:**
  - Backend: 175 passed, 4 skipped, ruff clean.
  - Frontend: `tsc`, `eslint` and the build pass, 11 routes.
  - Browser, checked:
    - the Valuation "no model" state and the demo result with the price signal;
    - the Valuation → Reports hand-off;
    - PDF generation and the inline preview (4 pages).
  - The PDF layout was checked through text extraction and the viewer's thumbnails, not a full-size
    visual read: no local PDF renderer can open the project folder.
- **Housekeeping:** I removed the unused create-next-app images from `frontend/public`. A test of a
  temporary PDF link made the browser pane offer a file download; I removed the file straight away.
- **Screenshots:** `docs/screenshots/app-valuation-no-model.jpg`, `app-valuation-demo.jpg` and
  `app-reports-preview.jpg`.

## Portfolio Simulator, Data Sources page, README (6 December, evening)

- **Portfolio Simulator** (`/portfolio`, `POST /api/v1/investment/portfolio`): up to 10 properties,
  one shared holding period, a scenario (rent, vacancy, costs, capital growth, interest rate) applied
  to all of them. Base and scenario totals, cumulative cash-flow chart, per-property table. All
  figures from the finance engine; limits applied by the scenario are reported per property.
- **Data Sources** (`/data`, `GET /api/v1/data/sources`): the source register joined with this
  installation's provenance files and run manifests (rows, period, import date). Sidebar link
  replaces the old landing-page anchor.
- **Tests:** 6 new (`tests/unit/test_portfolio.py`); 181 passed, 4 skipped without a database.
  Frontend `tsc`, `eslint`, `next build` pass.
- **Screenshots:** `docs/screenshots/readme/` (14 images, production build, 1440x900 at 2x, resized
  to 2160 px). Market pages shown in the labelled Demo data preview. The PDF report was rendered
  page by page and checked at full size.
- **README.md** written: purpose, users, use cases, bringing your own data, setup, architecture,
  limitations, credits. No licence chosen yet.
