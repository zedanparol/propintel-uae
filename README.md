# PropIntel UAE

**Judge Dubai property by registered deals, not asking prices.**

PropIntel UAE is an open-source property intelligence dashboard for Dubai. It turns the official
records you are entitled to download (Dubai Land Department sales, rental contracts and
valuations), open economic data and open map data into evidence you can act on: what similar
homes actually sold for, what they rent for, what a property is likely worth, what yield and cash
flow your numbers really give, and how a whole portfolio holds up when rents fall or rates rise.

Every figure on screen says what it is: a **registered record**, a **model estimate**, a
**calculation** (with its formula) or **your own assumption**. If a source has not been imported,
the page says so. It never fills the gap with invented numbers.

![The landing page: a 3D model of Downtown Dubai built from open building data](docs/screenshots/readme/01-landing-3d-city.jpg)

> Informational only. PropIntel is not an official or certified valuation, not financial advice
> and not a guarantee of returns. Historical records describe past registered deals, not properties
> currently for sale.

---

## Why it exists

Most people price Dubai property from listing portals. Listings show **asking prices**: what
sellers hope to get, often for units that are already sold or never existed. The Dubai Land
Department publishes what was **actually registered**: sales, mortgages, rental contracts
(Ejari) and valuations. The data is public, but it comes as large, raw CSV files that are hard to
use for one decision.

PropIntel closes that gap:

- **Registered evidence first.** Comparable sales, rents and trends come from records you
  import, each one traceable to its file, checksum, period and sample size.
- **Honest numbers.** Yields, cash flow and returns come from a deterministic finance engine with
  published formulas. No AI does arithmetic.
- **No silent gaps.** A missing source shows as missing. Demo previews are opt-in and labelled
  *Demo data* on every figure.
- **Your data stays yours.** It runs on your own machine. Raw data, cleaned data, trained models
  and AI history are git-ignored and never leave it.

## Who can use it

| You are… | Use PropIntel to… |
| --- | --- |
| **A buy-to-let investor** | Check a deal against registered sales and rents, test the yield and cash flow with your real costs and mortgage, and stress-test your whole portfolio. |
| **A home buyer** | See whether an asking price sits below, within or above the range that comparable registered sales support before you make an offer. |
| **A broker, adviser or property manager** | Prepare an evidence-based PDF report for a client, with sources, formulas, risks and limitations already written in. |
| **A landlord** | Compare your rent with registered contracts in the same community, and see what a vacancy or a service-charge rise does to your income. |
| **An analyst, researcher or student** | Explore communities, price and rent trends, and inflation-adjusted figures with full provenance, and extend the open pipeline. |

## What you can do with it

### 1. Check whether an asking price is fair

**Property Valuation** estimates a property's value from registered sales (a model trained on
your imported DLD data), with an 80% range, its reliability, the number of comparable sales and
the factors that moved the estimate. Enter an asking price and it says, with the range, whether
the price is *potentially undervalued*, *fairly priced* or *potentially overpriced*.

![Property Valuation, shown with the labelled Demo data preview](docs/screenshots/readme/10-valuation-demo.jpg)

### 2. Ask an analyst that can only use real tools

The **AI Property Analyst** answers questions such as *"Is a 2 bedroom in Dubai Marina for
AED 1.8M a good investment if rent is AED 120,000 a year?"*. Specialist agents (property research,
valuation, rental yield, market and an investment strategist) call the same tools as the rest of the app. Every number in
the answer is cited (E1, E2…) and opens its evidence: value, kind, source and formula. A validator
removes any sentence whose numbers it cannot trace to a tool result. It works fully offline with
rules and templates, and an LLM provider is optional.

![AI analyst answer with clickable evidence](docs/screenshots/readme/05-ai-analyst-evidence.jpg)

### 3. Stress-test a portfolio

The **Portfolio Simulator** takes up to ten properties, each with its own price, rent, vacancy,
costs, growth and mortgage. It then applies one scenario to all of them: rents down, vacancy up,
costs up, a different capital-growth rate, or dearer mortgages. You see the portfolio before and
after (cash flow, gross and net yield, cash-on-cash and total return) plus each property's
break-even occupancy. Capital growth is 0% unless you set it.

![Portfolio Simulator with the stress-test preset](docs/screenshots/readme/11-portfolio-simulator.jpg)
![Cumulative cash flow before and after the scenario, and the per-property impact](docs/screenshots/readme/12-portfolio-simulator-chart.jpg)

### 4. Explore Dubai in 3D

The **Property map** draws about 492,000 Dubai buildings in 3D from open data. Click a building to
see its name (from the building data, or from a place inside it), height and how that height is
known, area, nearest street, and the businesses inside. Once your DLD records are imported, it also
shows the records linked to the building. Ratings and reviews open in Google Maps, because
Google's terms do not allow them to be copied onto another map.

![Burj Khalifa selected on the property map](docs/screenshots/readme/03-property-map-burj-khalifa.jpg)
![Searching for Princess Tower in Dubai Marina](docs/screenshots/readme/04-property-map-marina-details.jpg)

### 5. Understand the market and inflation

- **Overview**: registered transactions, values, median price and price per sq ft, median rent,
  gross yield from comparable sales and rents, activity by quarter, and dataset freshness. Each
  figure shows its reporting period.
- **Market Intelligence**: price and sales trends for up to three communities, and prices
  indexed against UAE inflation.
- **Investment Explorer**: filter and rank communities by price, rent, yield and activity, then
  compare up to three.
- **Inflation Analysis**: the UAE consumer price index from the World Bank, yearly inflation, and
  a calculator that restates an amount in another year's money.

![Inflation Analysis with real World Bank CPI data](docs/screenshots/readme/06-inflation-world-bank-cpi.jpg)

| Overview | Market Intelligence | Investment Explorer |
| --- | --- | --- |
| ![Overview](docs/screenshots/readme/07-overview-demo.jpg) | ![Market Intelligence](docs/screenshots/readme/08-market-intelligence-demo.jpg) | ![Investment Explorer](docs/screenshots/readme/09-investment-explorer-demo.jpg) |

### 6. Produce a report you can hand over

**Reports** builds a PDF investment analysis with 13 sections:

1. Summary
2. Property details
3. Comparable sales
4. Valuation
5. Rental analysis
6. Gross and net yield, with formulas
7. Your assumptions
8. A year-by-year scenario
9. Market trends and inflation
10. Rule-based risk flags, with a sensitivity table
11. Sources
12. Limitations
13. Date and disclaimer

Sections without data state why, and every figure comes from the tool that owns it. Start a
report from the Valuation page or from any analyst answer.

![Pages of a generated PDF report](docs/screenshots/readme/14-pdf-report.jpg)

### 7. See exactly where the data comes from

**Data sources** lists every source the platform knows. For each one it shows how the source can
be obtained legally, its licence, its checked status, and what this installation has imported:
rows, coverage period and import date.

![Data sources page](docs/screenshots/readme/13-data-sources.jpg)

There is also a **Rental Yield Calculator** on the landing page for quick, single-property checks.

![Rental yield calculator](docs/screenshots/readme/02-landing-yield-calculator.jpg)

> **About these screenshots.** They were taken on 6 December 2026 from a local production build.
> No DLD records were imported on that machine, so the Overview, Market Intelligence, Investment
> Explorer and Valuation pages are shown in their opt-in preview, and every figure on them is
> marked *Demo data*. Without the preview, those pages say the data is not imported. The map
> (Overture and GHSL open data), the inflation figures (World Bank), and all calculations in the
> analyst, simulator, calculator and report come from real data or real calculations.

---

## Use it with your own legitimate data

PropIntel does not ship with property data and does not scrape anything. You bring data you are
entitled to use.

| Data | Where to get it | Terms to respect |
| --- | --- | --- |
| DLD transactions, rental contracts (Ejari), valuations, projects | [Dubai Data](https://data.dubai/en/data-and-statistics) dataset pages, or the [DLD open-data portal](https://dubailand.gov.ae/en/open-data/real-estate-data/) ("Download as CSV" after a search) | Dubai Data Open Data Licence, or the DLD website terms (personal, non-commercial use, no redistribution without written agreement). Downloads are manual: the portal is captcha-protected, and PropIntel never bypasses it. |
| UAE inflation, GDP, population | World Bank API: `propintel fetch worldbank` downloads it automatically | CC BY 4.0 |
| Buildings, places, roads, heights for the map | Overture Maps (release 2026-11-18.0) and GHSL GHS-BUILT-H | ODbL 1.0 / CDLA-Permissive-2.0 / CC BY 4.0, credited on the map |
| Your own figures | Purchase price, tenancy contract rent, service-charge invoices, mortgage offer | Yours. Enter them in the Calculator, Simulator, Valuation and Reports, where they are labelled *your assumption*. |

**Importing DLD files**

1. Download the CSV files (keep the original file names; download every numbered part).
2. Put them in `data/inbox/`.
3. Run `propintel ingest-inbox`. Each file is checked against the expected layout, cleaned, and
   stored with its checksum, row counts, reporting period and a validation report. A file that
   cannot be imported stays in the inbox with a note saying why.
4. Run `propintel train-valuation` to train the valuation model on your imported sales. It
   compares linear, random-forest and XGBoost models on quarterly time folds and calibrates an 80%
   range on held-out sales.

From then on the market pages, valuation, analyst and reports use your records, each figure
showing its source, period and sample size. Check the licence of every dataset before any
commercial use. See [docs/data-sources.md](docs/data-sources.md) for the checks behind each source.

---

## Run it locally

**Requirements:** Python 3.12, Node.js 20 or newer, and optionally Docker (for PostgreSQL/PostGIS).

```bash
# Backend API (http://localhost:8000, interactive docs at /api/docs)
cd backend
python -m venv .venv
.venv/Scripts/activate        # Windows; use `source .venv/bin/activate` on macOS/Linux
pip install -r requirements.lock -e .
uvicorn app.main:app --port 8000

# Frontend (http://localhost:3000)
cd frontend
npm install
npm run dev
```

The pages work without a database. The market pages read the pipeline's cleaned files, and
everything else is calculated on request. To run the full stack in Docker (PostgreSQL with
PostGIS, API, web and migrations), copy `.env.example` to `.env` and use `make up`, or
`./scripts/dev.ps1 up` on Windows. `make help` lists every command.

Useful backend commands:

| Command | Does |
| --- | --- |
| `propintel status` | Show database, PostGIS and configuration status |
| `propintel fetch worldbank` | Download and import UAE indicators from the World Bank API |
| `propintel ingest-inbox` | Import every recognised file in `data/inbox/` |
| `propintel ingest …` | Validate and clean one source file into `data/processed` |
| `propintel train-valuation` | Train and evaluate the valuation model on imported DLD sales |

The 3D map reads building tiles generated from the Overture and GHSL files
(`backend/app/maps/export_buildings.py`, steps in
[docs/3d-property-map-plan.md](docs/3d-property-map-plan.md)). To skip that step, download the
ready-made tiles from the
[map data release](https://github.com/zedanparol/propintel-uae/releases/tag/map-data-2026-11-18)
(34 MB, ODbL 1.0) and unzip them into `prototypes/property-map/data/`. The tiles are not committed
to the repository because of their size.

**Optional AI provider.** The analyst runs offline by default. Set `LLM_PROVIDER=openai` and
`OPENAI_API_KEY` in `.env` to let a language model write the wording; numbers still come only from
tools. The OpenAI path has not been tested against the live API yet.

## How it is built

```
frontend/   Next.js 16 (App Router, React 19, Tailwind 4), MapLibre GL for the 3D map,
            hand-built SVG charts with table views
backend/    FastAPI (versioned REST API, OpenAPI docs, structured errors, rate limits)
  app/pipelines/  source register, connectors, validation and cleaning, provenance per file
  app/services/   finance engine, market statistics, CPI, valuation, portfolio, data sources
  app/ml/         valuation features, model selection, conformal prediction intervals
  app/agents/     LangGraph analyst: intent, specialists, evidence store, number validator
  app/reports/    PDF reports (reportlab + matplotlib)
  app/maps/       building enrichment and map tile export
data/       raw/, processed/, inbox/ (contents git-ignored)
docs/       data sources, design plan, map plan, screenshots
```

Main API endpoints: `POST /api/v1/investment/analyse`, `POST /api/v1/investment/portfolio`,
`POST /api/v1/valuation/predict`, `POST /api/v1/ai/chat`, `POST /api/v1/reports/generate`,
`GET /api/v1/market/*`, `GET /api/v1/economics/cpi`, `GET /api/v1/data/sources`,
`GET /api/v1/health`.

**Tests:** `cd backend && python -m pytest` runs 181 tests, which passed locally on 6 December
2026. Four database tests skip when no database is running. The frontend is checked with
`npx tsc --noEmit`, `npm run lint` and `npm run build`.

## Status and limitations

- No DLD data is bundled. Market pages, valuation and comparables need your imports, and stay
  empty (clearly labelled) until then.
- The valuation model is trained per installation on the data you import. Its quality depends on
  how much data that is, and the page shows its reliability.
- Loading imported records into PostgreSQL, the admin upload page and the transactions/rentals
  listing endpoints are still to be built.
- Map colours and window textures are illustrative, not surveyed. Heights are published,
  derived from floor counts, or estimated from satellite data, and each building says which.

## Credits

Buildings, places, divisions and roads: © Overture Maps Foundation and OpenStreetMap
contributors (ODbL). Height estimates: GHSL GHS-BUILT-H R2023A, European Commission JRC
(CC BY 4.0). Base map: OpenFreeMap, © OpenMapTiles, data from OpenStreetMap. Economic data: World
Bank World Development Indicators (CC BY 4.0). Property records, when imported: Dubai Land
Department open data.

## Licence

The code is released under the [MIT License](LICENSE).

The licence covers this repository's code and documentation only. Data you import keeps its own
terms: DLD and Dubai Data files, Overture, OpenStreetMap, GHSL and World Bank data are licensed by
their publishers (see [Credits](#credits) and [docs/data-sources.md](docs/data-sources.md)).
The MIT License does not grant any rights to that data.
