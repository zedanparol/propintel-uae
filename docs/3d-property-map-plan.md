# 3D property map: plan

**Request (2026-12-06).** A high-end 3D map of the UAE that shows every building as it looks in
real life. Selecting a building should show whether flats are available. If none are, it should
show what units there were rented or sold for, in the style of a listings portal.

This plan explains what can be built legally and honestly, what needs an external key or licence
first, and in what order the work will happen.

## What can be built, and from what

| Need | Source | Status | Notes |
| --- | --- | --- | --- |
| Building footprints, heights and floor counts | **Overture Maps buildings** (release 2026-11-18.0), licensed under ODbL | Verified: downloaded for a Dubai Marina pilot (3,410 buildings). A Dubai-wide download is running | In the pilot, 13% of buildings have a published height, 17% a floor count and 16% a name. Heights are therefore labelled per building: *published*, *estimated from floors*, or *unknown* (drawn at a low default height in a muted colour). A guessed height is never shown as a measurement |
| Base map: streets, water, land | **OpenFreeMap** vector tiles (OpenMapTiles schema) | Verified: free, no key, commercial use allowed | Credit line: "OpenFreeMap © OpenMapTiles Data from OpenStreetMap" |
| Photorealistic buildings ("as they look in real life") | **Google Photorealistic 3D Tiles** (Map Tiles API) | **Needs your Google Cloud API key and billing.** Not available until you provide them | Display only: no caching beyond the HTTP headers, Google logo and credits shown, and nothing derived from the tiles. Dubai coverage is not yet confirmed. Built as an optional layer that shows "unavailable" until a key is set |
| Sale prices and rents per building | **DLD registers on Dubai Data** (`sales` and `rents` pipelines) | Pipelines ready; files not yet downloaded | Transactions carry `building_name_en` and `project_number`. Rent contracts carry the project but no building name, so rents are shown at project level |
| Heights for buildings with none | **GHSL GHS-BUILT-H R2023A** (JRC, CC BY 4.0), average building height per ~90 m cell, 2018 | Verified and used: fills 346,243 of 463,642 buildings that had no height, labelled "estimated from 100 m grid" | A neighbourhood average: never replaces a published height or a floor count |
| "Is a flat available now?" | A listings feed from a portal such as Bayut or Property Finder | **Not available** | Neither offers a public listings API, as far as checked. Bayut's terms page was down when checked, so its terms remain unread; scraping is treated as not allowed. The panel says "Availability: no licensed listings source" rather than guessing |

**What will not be done, and why.** Building 3D models from Google satellite, Maps or Street View
imagery, or scraping those images, is explicitly forbidden by Google's Map Tiles API policies:
"Don't create content based on Google Maps Content. For example, don't ... build 3D or terrain
models." Scraping Bayut listings is also out. Both would make the product unlawful to run, and
asking prices would be confused with completed sales, which the brief forbids.

## How the map works

1. **Buildings pipeline** (`backend/app/pipelines/datasets/buildings.py`). It reads the Overture
   GeoParquet and keeps the raw file with its provenance (release, bounding box, ODbL). It cleans
   names (English and Arabic), heights, floors and class. It derives a `render_height` and a
   `height_basis`, and flags implausible heights and broken geometry. The usual validation report
   records all of this.
2. **Map tiles for the browser** (`backend/app/maps/export_buildings.py`). Buildings are split into
   a grid of small GeoJSON cells, about 2 km square, with an index. The browser loads only the cells
   in view, so Dubai's hundreds of thousands of buildings stay fast.
3. **Linking buildings to official records** (`backend/app/maps/link_records.py`). A building is
   linked to DLD transactions when its normalised name matches exactly one `building_name_en`.
   Names that match several buildings are left unlinked and listed for review. Every link records
   its method, and the panel shows "matched by name".
4. **The map** (`prototypes/property-map/`, MapLibre GL). It shows extruded buildings with lighting
   on a dark base map, a tilted camera, and smooth fly-to. Hovering highlights a building; clicking
   it opens a side panel with:
   - the building's name, height and its basis, floors, footprint and class, with the data source;
   - official records: recent sales (date, AED, price per sq ft, rooms, size) and a rent summary
     for the project. Each figure is labelled "DLD record" or "calculated";
   - availability, which reads "no licensed listings source";
   - credits for DLD via Dubai Data, Overture and ODbL, and OpenFreeMap.

   A **Demo data** switch fills the panel with made-up records, each clearly marked "Demo data", so
   the listing-style design can be reviewed before real files arrive.
5. **Later, in the frontend phase.** The prototype moves into the Next.js app as the
   `/explore/map` page, using the FastAPI endpoints instead of static files. It gains the
   photorealistic layer when a key exists, and the other emirates once there is data for them. The
   UAE-wide footprint download is large, so it comes after Dubai.

## Missing external requirements

- A Google Map Tiles API key with billing, for the photorealistic layer. This is optional.
- A licensed listings feed, if live availability is wanted. This needs an agreement with a portal.
- The DLD files from Dubai Data, for real prices: the downloads described in
  [data-sources.md](data-sources.md).
- A GeoDubai request, before Dubai Municipality community boundaries appear on a public site.
