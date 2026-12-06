# Data sources

This document covers what PropIntel UAE uses, how each source can be accessed, and under which
terms. Each statement says how it was checked: by an HTTP request or in a browser, on 1 or 2
December 2026. Statements that were not checked say so. Raw files stay on the machine that
ingests them and are never committed to the repository.

## Summary

| Source | What it holds | How it can be accessed | Status | Terms |
| --- | --- | --- | --- | --- |
| [Dubai Data (DDSE)](https://data.dubai/en/data-and-statistics), formerly Dubai Pulse | DLD registers, DLD's official sale index, the area lookup, Dubai Municipality community boundaries, the Dubai CPI | Each dataset page has a Download button. On the one page whose file list was checked (Real Estate Transactions), the files are gzip-compressed CSV in numbered parts. API access needs a key and secret, e-mailed after a dataset is granted | **Preferred source.** Column names taken from the public data previews. Nothing downloaded yet | Dubai Data Open Data Licence, as read on one dataset page (see below) |
| [DLD open-data portal](https://dubailand.gov.ae/en/open-data/real-estate-data/) | Transactions, rental contracts, valuations, projects and more, for the **current calendar year only** | "Download as CSV" after a search. Every tab uses Google reCAPTCHA, so downloads are manual | Reachable. Not automated, by design | DLD website Terms & Conditions: personal, non-commercial use; no redistribution without a written agreement |
| [World Bank WDI](https://data.worldbank.org/country/united-arab-emirates) | UAE CPI (2010 = 100), inflation, GDP, GDP growth, population | Documented public API, no key | **Ingested** 2026-12-01: 212 observations | CC BY 4.0 |
| [FCSC](https://fcsc.gov.ae/national-summary-data/) | UAE national CPI | The site blocks automated requests (Cloudflare 403), so downloads are manual | Not downloaded | Not yet checked |
| [SCAD](https://www.statad.gov.ae/prices) | Abu Dhabi CPI | Web pages and indicator views; download format not yet checked | Not downloaded | Not yet checked |

## Map data (3D property map)

All open data, downloaded for the Dubai box (54.89, 24.79, 55.65, 25.36) with the
`overturemaps` tool, Overture release 2026-11-18.0, and kept unchanged under `data/raw`.

| Source | Used for | Licence | Status |
| --- | --- | --- | --- |
| Overture buildings and building parts | Footprints, heights, floors, the 8,255 names in the building data | ODbL 1.0 | Ingested: 492,192 buildings |
| Overture places | Names for buildings that a building-level place occupies (hotel, mall, school, "... Tower"); the places listed inside each building | CDLA-Permissive-2.0 (most records), Apache-2.0 (Foursquare), CC0-1.0 (AllThePlaces), read per record | Ingested: 107,026 places. No ratings or reviews in this dataset |
| Overture division areas | The neighbourhood in each building's description | ODbL 1.0 (OpenStreetMap records), CC BY 4.0 (others) | Ingested: 500 areas. Not the official Dubai Municipality community boundaries |
| Overture road segments | The nearest named street in each description | ODbL 1.0 | Ingested: 276,229 segments, 52,348 named |
| Overture addresses | Would give street addresses | (various) | Checked: 0 rows for the UAE in this release |
| GHSL GHS-BUILT-H R2023A | Height estimates where none is published | CC BY 4.0 | Ingested: tile R7_C24 |
| OpenFreeMap (positron style) | Basemap, loaded live | ODbL (OpenStreetMap data) | Live, no key |

**Names.** Only 1.7% of buildings carry a name in the building data. Places add names to
2,819 more (10,173 in total). A place names a building only if it is a building-level category, has
confidence of at least 0.5, and is not a shop, office, short-let operator or community name.
Every other building gets a description (kind, neighbourhood, nearest street), labelled as a
description and never shown as a name. The map says which source each name came from.

**Ratings and reviews: not shown, by Google's terms.** The Google Maps Platform Terms
(section 3.2.3) forbid using Places content, ratings and reviews included, "with or near a
non-Google Map", and forbid caching it. This map is MapLibre on OpenStreetMap data, so
Google ratings cannot be shown on it. Each building and each place inside it links to its
Google Maps page instead, using documented Maps URLs (no key, no stored Google data).
Scraping Google is not an option. No open dataset with ratings for Dubai was found.

**Realistic look.** Colours come from Overture's facade colour where recorded (51
buildings). Everywhere else they come from a palette by kind and height (glass towers, stone
and render mid-rise, cream villas), with window textures drawn in the browser. They are
illustrative, and the map says so. The "Height data" view shows the evidence colours instead.
Photorealistic 3D (Google Photorealistic 3D Tiles, Cesium ion) needs a key and its own
terms, and no key has been supplied.

## Dubai Data datasets used

Every dataset page is `https://data.dubai/en/l/<id>`. Its "Data Table" tab shows up to 7,000
rows to any visitor. The column names below are the keys of those preview records. They are
**assumed** to equal the CSV headers; no downloaded file has confirmed this yet. When the first
files are imported, the pipelines check every header and refuse a file that does not match.

| Dataset | Id | Pipeline | What the preview showed (2026-12-02) |
| --- | --- | --- | --- |
| Real Estate Transactions | 470061 | `sales` | 47 keys including `load_timestamp`, e.g. `transaction_id`, `instance_date` (YYYY-MM-DD), `trans_group_en`, `reg_type_en`, `area_id`, `area_name_en`, `procedure_area` (sq m), `actual_worth` (AED), `meter_sale_price`, `rooms_en`, `has_parking` (0/1), `project_number`, `building_name_en`, party counts by role (roles not documented, so not mapped to buyers or sellers). File list: **two gzip parts of about 586 MB each** (`transactions_2026-12-01_16-01-22_0001.csv.gz` and `_0002`) |
| Rent Contracts | 468586 | `rents` | `contract_id` and `line_number`, start and end dates, `contract_amount`, `annual_amount`, `no_of_prop`, `actual_area`, `ejari_bus_property_type_en` (e.g. Unit), `ejari_property_type_en` (e.g. Flat), `ejari_property_sub_type_en` (e.g. "3 bed rooms+hall"), `is_free_hold` (0/1), `tenant_type_en`. No registration date |
| Property Valuation Records | 470325 | `valuations` | `procedure_number`, `procedure_year`, `instance_date` (with time), `procedure_area`, `actual_area`, `actual_worth`, `property_total_value`, `row_status_code` |
| Real Estate Projects | 467654 | `projects` | 3,505 rows. In the two preview rows, `project_name` and `developer_name` are in Arabic and there is no English name column. The transactions register has `project_name_en` with a `project_number`; whether the numbers match is not yet checked. Status values include `NOT_STARTED` |
| Lookup Dubai Community Areas | 465592 | `areas` | 301 rows: `area_id`, `name_en`, `name_ar`, `municipality_number` (published as 0 for some areas) |
| Residential Properties Sale Index | 468732 | `sale_index` | DLD's official index: one row per month (159 rows), with index and "price index" columns for all, flats and villas, at monthly, quarterly and yearly frequency |
| Consumer Price Index, base year 2021 | 724471 | `dubai_cpi` | **January 2022 to December 2025**, 48 months x 14 series (general index and 13 divisions), with weights that add up to 100 |
| Monthly Inflation, base year 2014 | 726584 | not yet | 13 series, January 2015 to December 2021. The values *appear* to be month-on-month percentage changes; for example, the general index rises 2.04% in January 2018, when VAT started. This reading is not yet confirmed from the dataset's documentation |
| Communities (Dubai Municipality) | 461494 | not yet | KML boundaries, no data preview. Its description asks anyone who integrates the data into websites or apps to submit a request first through GeoDubai (geodubai.dm.gov.ae) |

**Arabic values that are kept:** `areas.name_ar`, `dubai_cpi.series_ar` (the النوع column), and
`projects.project_name` and `developer_name` (Arabic as published). The other `..._ar` columns of
the transactions and rents files are set aside.

**CPI before 2022.** A catalogue search for "price index", "inflation" and "CPI" found no Dubai
CPI index series for 2015 to 2021. It found only the monthly changes above, and annual inflation
(724527). If those values are confirmed to be month-on-month changes, a Dubai CPI from 2015 can be
rebuilt by chaining them. Linking that series to the 2021 base also needs the January 2022 change
on the new base: dataset 726598, "Monthly Percentage Change in Consumer Price Index - Base Year
2021" (layout not yet checked). Before 2015, only the World Bank's annual UAE CPI is available.

## Dubai Data Open Data Licence

**Where this was checked.** The licence text below was read on the Real Estate Transactions page
(470061) only. Every dataset's metadata field says "Licence: Not Specified". PropIntel *assumes*
the same licence applies to the other Dubai Data datasets it uses. This assumption should be
confirmed on each dataset page before a public deployment. The CPI is published by DDSE, a
different publisher, so it needs that check too.

Summary of the clauses as read. This is not legal advice.

- **2.1 Rights.** Worldwide, royalty-free, non-exclusive use, for commercial and non-commercial
  purposes.
- **2.2 Not covered.** Third-party rights, trademarks, images and logos, personal data, and
  private-entity data. Using any of these needs separate permission.
- **2.3 Prohibited use.** No illegal or misleading use, no presenting the data incorrectly, and no
  disclosing personal or private-entity data.
- **3.1 Downstream use.** Others may be allowed to use the data, but no additional or different
  terms may be imposed on them.
- **3.2.1 Attribution.** A work that uses the data must name the creator or originator, keep any
  copyright notice, and link to the original material where reasonably practicable, in each case
  where such details are supplied.
- **3.2.2 Names.** The clause reads: *"You must not use Our name or identification, or that of the
  Dubai Government, in connection with any Work Product nor otherwise attribute or associate any
  Work Product"* with them. This sits uneasily with 3.2.1. PropIntel names the originator only in
  the attribution line that 3.2.1 requires, uses no logos, and makes no other use of those names.
  How the two clauses fit together should be reviewed before launch.
- **3.3 Adapted material.** A modified copy of the data (a translation, arrangement or adaptation)
  must be made available under the same licence. A Work Product, such as an app or a study built on
  the data, need not be.
- **3.5 and 3.6 Selling.** Work Products and adapted material may be sold; the original data may
  not be sold or resold.
- **4 and 5.** The data is provided as is, with no warranty or liability. A breach can end the
  rights.

## What this means for the product

1. **Use Dubai Data, not the DLD portal.** Dubai Data has more history and appears to carry an
   open licence. The portal covers only the current year, and its terms forbid redistribution.
2. **Attribution.** Each import records its dataset page as the source URL. Pages that show the
   data credit "Dubai Land Department, via Dubai Data", with that link, and add a statement that
   PropIntel is independent. No logos are used.
3. **Personal and company data (clauses 2.2 and 2.3).** Developer names in the project register
   are company data. Clause 2.3 forbids disclosing *private-entity data*, so before developer names
   appear in the interface, someone must decide whether that rule applies to them.
4. **Exports.** Offering cleaned records for download would create adapted material, which must be
   shared under the same licence (3.3).
5. **Community map.** The Dubai Municipality boundaries need a GeoDubai integration request before
   they appear on the public site.
6. **Official price indices exist.** PropIntel shows DLD's sale index as published. A CPI-adjusted
   price in PropIntel is a purchasing-power comparison, not a property price index, and the
   interface says so.

## Rebasing notes

- The World Bank UAE CPI is expressed as 2010 = 100 and comes from the IMF's International
  Financial Statistics.
- On Dubai Data, the Dubai CPI is 2021 = 100 from 2022 onwards. For earlier months, see "CPI before
  2022" above.
- SCAD announced that the Abu Dhabi CPI uses 2024 as its new base year, effective January 2026.
- PropIntel never mixes bases in one calculation: series are chain-linked first, on an overlap
  period, by `app/services/cpi.py`. Recording the link factor in a run's transformation log is
  planned for the CPI linking step, which is not yet written.

## Importing downloaded files

1. Download each file from its Dubai Data page (CSV), keeping the file names. Download every
   numbered part of a large register.
2. Put the files in `data/inbox/`, which is git-ignored. Compressed `.csv.gz` files work as they
   are, and so does a gzip file that the browser saved as `.csv`. Excel files must be `.xlsx`.
3. Run `propintel ingest-inbox`, or `./scripts/dev.ps1 cli ingest-inbox` in Docker. Each dataset
   is recognised from its column names. Numbered parts (`_0001`, `_0002` ...) are imported together
   as one version, once parts 1 to N are all present. The file's modification time is recorded as
   its retrieval time. Each raw file is kept byte for byte under `data/raw/`. The cleaned data, a
   manifest and a validation report go under `data/processed/<dataset>/<source>/`.
4. A file that is not imported stays in the inbox, with a `.not-imported.txt` note saying why.
   Reasons include an unknown layout, a missing part, a damaged download, and the wrong source.

Large files are cleaned in chunks of 100,000 rows. Duplicates and outliers are then checked across
the whole file. A test on a **synthetic** file of 4 million rows in the transactions layout took
about 70 seconds, with a peak memory of 0.95 to 1.2 GB, on the development machine (16 GB RAM).
Real files have more varied values, so their time and memory will differ.

**Where the data lives.** The data stays in the project's `data/` folder. Because the project is
inside OneDrive, OneDrive will sync these files, which can reach several gigabytes. `DATA_DIR` in
`.env` moves the data for commands run on the host (`propintel ...`) but not inside Docker: the
compose file always mounts `./data`.
