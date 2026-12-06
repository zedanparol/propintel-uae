"""The data-source register: every source the platform knows about, how it can be
accessed, its licence terms, and its verified status. Facts here come from the source
checks of 2026-12-01 and 2026-12-02 (docs/data-sources.md); unverified items say so."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SourceDef:
    key: str
    name: str
    publisher: str
    category: str
    emirate_code: str | None
    homepage_url: str
    access_method: (
        str  # documented_api | official_file_download | undocumented_web_endpoint | manual_download | unavailable
    )
    access_detail: str
    licence_name: str | None
    licence_url: str | None
    attribution: str
    status: str  # available | partial | unavailable | not_checked
    status_detail: str


DLD_TERMS = "DLD website Terms & Conditions: personal, non-commercial use; no redistribution without written agreement"
DLD_PORTAL = "https://dubailand.gov.ae/en/open-data/real-estate-data/"
# The licence text was read on ONE dataset page, Real Estate Transactions (470061), on 2026-12-02. It is
# assumed, not yet checked, to be the one shown on the other Dubai Data pages (their metadata says
# "Not Specified"). Summary and caveats in docs/data-sources.md.
DUBAI_DATA_LICENCE = "Dubai Data Open Data Licence"
DUBAI_DATA_LICENCE_URL = (
    "https://data.dubai/documents/20117/0/Open+Data+License+-+English+%284%29.pdf/b4116590-0abb-ee75-5d74-ca33eca79b64"
)
_DLD_MANUAL = (
    "Download as CSV from the DLD open-data portal after a search (the portal uses reCAPTCHA, so downloads "
    "are manual), then import the file. The portal date filter covers the current calendar year only."
)

SOURCES: dict[str, SourceDef] = {
    s.key: s
    for s in [
        SourceDef(
            "dld_sales",
            "DLD transactions (sales, mortgages, gifts)",
            "Dubai Land Department",
            "sales",
            "DXB",
            DLD_PORTAL + "#transaction",
            "manual_download",
            _DLD_MANUAL,
            DLD_TERMS,
            None,
            "Source: Dubai Land Department open data",
            "partial",
            "Portal reachable; CSV export available after a captcha-checked search; current year only.",
        ),
        SourceDef(
            "dld_rents",
            "DLD rental contracts (Ejari)",
            "Dubai Land Department",
            "rents",
            "DXB",
            DLD_PORTAL + "#rent",
            "manual_download",
            _DLD_MANUAL,
            DLD_TERMS,
            None,
            "Source: Dubai Land Department open data",
            "partial",
            "Portal reachable; no contract number in the export; current year only.",
        ),
        SourceDef(
            "dld_valuations",
            "DLD valuation transactions",
            "Dubai Land Department",
            "valuations",
            "DXB",
            DLD_PORTAL + "#valuation",
            "manual_download",
            _DLD_MANUAL,
            DLD_TERMS,
            None,
            "Source: Dubai Land Department open data",
            "partial",
            "Portal reachable; current year only.",
        ),
        SourceDef(
            "dld_projects",
            "DLD projects",
            "Dubai Land Department",
            "projects",
            "DXB",
            DLD_PORTAL + "#project",
            "manual_download",
            _DLD_MANUAL,
            DLD_TERMS,
            None,
            "Source: Dubai Land Department open data",
            "partial",
            "Portal reachable; the project register lists about 4,263 projects.",
        ),
        SourceDef(
            "dubai_data_dld",
            "DLD registers on Dubai Data (transactions, rents, valuations, projects, area lookup, sale index)",
            "Dubai Land Department via Dubai Data and Statistics Establishment",
            "sales",
            "DXB",
            "https://data.dubai/en/data-and-statistics",
            "official_file_download",
            "Download the CSV from each dataset page (data.dubai/en/l/<id>). On the Real Estate Transactions page "
            "(the only one whose file list was checked) the files are gzip-compressed CSV in numbered parts. Put "
            "the files in data/inbox and run ingest-inbox. "
            "Scheduled refreshes need API access: a key and secret are e-mailed after a dataset grant "
            "(OAuth client-credentials).",
            DUBAI_DATA_LICENCE,
            DUBAI_DATA_LICENCE_URL,
            "Source: Dubai Land Department, published on Dubai Data (data.dubai) under the Dubai Data Open Data "
            "Licence. Not affiliated with or endorsed by the Dubai Land Department or the Government of Dubai.",
            "partial",
            "Column names taken from each dataset's public data preview (JSON keys) on 2026-12-02, assumed to match "
            "the CSV headers; not yet confirmed with a downloaded file. Real Estate Transactions is listed as two "
            "gzip parts of about 586 MB each.",
        ),
        SourceDef(
            "ddse_cpi",
            "Dubai consumer price index, base year 2021 (general index and 13 divisions, with weights)",
            "Dubai Data and Statistics Establishment",
            "cpi",
            "DXB",
            "https://data.dubai/en/l/724471",
            "official_file_download",
            "Download the CSV from the dataset page on Dubai Data and import it. Its public preview covers January "
            "2022 to December 2025 (48 months x 14 series). For January 2015 to December 2021, the catalogue search "
            "found only 'Monthly Inflation - Base Year 2014' (726584), whose values appear to be month-on-month "
            "changes (not yet confirmed).",
            DUBAI_DATA_LICENCE,
            DUBAI_DATA_LICENCE_URL,
            "Source: Dubai Data and Statistics Establishment, published on Dubai Data under the Dubai Data Open "
            "Data Licence.",
            "partial",
            "Layout and coverage checked in the public data preview on 2026-12-02; file not downloaded yet.",
        ),
        SourceDef(
            "fcsc_cpi",
            "UAE consumer price index",
            "Federal Competitiveness and Statistics Centre",
            "cpi",
            None,
            "https://fcsc.gov.ae/national-summary-data/",
            "manual_download",
            "The website blocks automated requests (Cloudflare 403); download by hand and import.",
            None,
            None,
            "Source: FCSC",
            "partial",
            "Checked 2026-12-02: reachable in a browser only.",
        ),
        SourceDef(
            "scad_cpi",
            "Abu Dhabi consumer price index",
            "Statistics Centre Abu Dhabi",
            "cpi",
            "AUH",
            "https://www.statad.gov.ae/prices",
            "manual_download",
            "Indicator pages reachable; base year changed to 2024 from January 2026. Download format not checked yet.",
            None,
            None,
            "Source: Statistics Centre Abu Dhabi",
            "partial",
            "Checked 2026-12-02.",
        ),
        SourceDef(
            "overture_buildings",
            "Overture Maps buildings (footprints, heights, floors, names)",
            "Overture Maps Foundation (data from OpenStreetMap, Microsoft ML Buildings and others)",
            "buildings",
            None,
            "https://docs.overturemaps.org/guides/buildings/",
            "official_file_download",
            "Public GeoParquet release on S3/Azure, downloaded for a bounding box with the overturemaps tool "
            "(release YYYY-MM-DD.N, monthly).",
            "ODbL 1.0",
            "https://opendatacommons.org/licenses/odbl/1-0/",
            "Buildings: Overture Maps Foundation, © OpenStreetMap contributors and other sources (ODbL)",
            "available",
            "Verified 2026-12-06: release 2026-11-18.0 downloaded for a Dubai Marina pilot (3,410 buildings; 13% "
            "with a published height).",
        ),
        SourceDef(
            "overture_places",
            "Overture Maps places (named points of interest: hotels, malls, towers, schools, shops)",
            "Overture Maps Foundation (data from Meta, Microsoft, Foursquare, AllThePlaces and others)",
            "buildings",
            None,
            "https://docs.overturemaps.org/guides/places/",
            "official_file_download",
            "Public GeoParquet release (theme=places, type=place), downloaded for a bounding box with the "
            "overturemaps tool.",
            "CDLA-Permissive-2.0 (most records); Apache-2.0 (Foursquare); CC0-1.0 (AllThePlaces)",
            "https://cdla.dev/permissive-2-0/",
            "Places: Overture Maps Foundation (CDLA-Permissive-2.0, Apache-2.0, CC0-1.0 by source)",
            "available",
            "Verified 2026-12-06: release 2026-11-18.0, 107,026 places in the Dubai box; licence read per record "
            "from the sources field. No ratings or reviews in this dataset.",
        ),
        SourceDef(
            "overture_divisions",
            "Overture Maps division areas (neighbourhoods, communities, localities)",
            "Overture Maps Foundation (data from OpenStreetMap and others)",
            "buildings",
            None,
            "https://docs.overturemaps.org/guides/divisions/",
            "official_file_download",
            "Public GeoParquet release (theme=divisions, type=division_area), downloaded for a bounding box.",
            "ODbL 1.0 (OpenStreetMap-derived records); CC BY 4.0 (others)",
            "https://opendatacommons.org/licenses/odbl/1-0/",
            "Areas: Overture Maps Foundation, © OpenStreetMap contributors (ODbL) and others (CC BY 4.0)",
            "available",
            "Verified 2026-12-06: 500 areas in the Dubai box (228 neighbourhoods, 212 macrohoods). Not the official "
            "Dubai Municipality community boundaries.",
        ),
        SourceDef(
            "overture_transportation",
            "Overture Maps road segments (street names)",
            "Overture Maps Foundation (data from OpenStreetMap)",
            "buildings",
            None,
            "https://docs.overturemaps.org/guides/transportation/",
            "official_file_download",
            "Public GeoParquet release (theme=transportation, type=segment), downloaded for a bounding box.",
            "ODbL 1.0",
            "https://opendatacommons.org/licenses/odbl/1-0/",
            "Streets: Overture Maps Foundation, © OpenStreetMap contributors (ODbL)",
            "available",
            "Verified 2026-12-06: 276,229 segments in the Dubai box, 52,348 with a name. Overture has no UAE "
            "addresses in this release (0 rows).",
        ),
        SourceDef(
            "ghsl_built_h",
            "GHSL building height GHS-BUILT-H R2023A, average net building height (ANBH), 2018",
            "European Commission, Joint Research Centre",
            "buildings",
            None,
            "https://human-settlement.emergency.copernicus.eu/ghs_buH2023.php",
            "official_file_download",
            "Raster tiles on the JRC open-data server (WGS84, 3 arc-seconds, about 90 m); Dubai is tile R7_C24.",
            "CC BY 4.0",
            "https://creativecommons.org/licenses/by/4.0/",
            "Building height estimates: GHS-BUILT-H R2023A, © European Union 1995-2026, CC BY 4.0 "
            "(Pesaresi et al. 2024, doi:10.1080/17538947.2024.2390454); used as cell averages, values unchanged",
            "available",
            "Verified 2026-12-06: copyright.txt (CC BY 4.0) and the data package definitions (ANBH = built volume / "
            "built surface per cell). Tile R7_C24 downloaded.",
        ),
        SourceDef(
            "world_bank",
            "World Bank World Development Indicators (UAE)",
            "World Bank",
            "macro",
            None,
            "https://data.worldbank.org/country/united-arab-emirates",
            "documented_api",
            "World Bank Indicators API v2 (JSON, no key).",
            "CC BY 4.0",
            "https://datacatalog.worldbank.org/public-licenses#cc-by",
            "Source: World Bank, World Development Indicators (CC BY 4.0)",
            "available",
            "Verified and ingested 2026-12-01 (212 annual observations).",
        ),
    ]
}


# Dubai Data dataset pages (data.dubai/en/l/<id>), recorded as each import's source URL so
# attribution can link to the original material (licence clause 3.2.1).
DUBAI_DATA_PAGES = {
    "sales": "https://data.dubai/en/l/470061",
    "rents": "https://data.dubai/en/l/468586",
    "valuations": "https://data.dubai/en/l/470325",
    "projects": "https://data.dubai/en/l/467654",
    "areas": "https://data.dubai/en/l/465592",
    "sale_index": "https://data.dubai/en/l/468732",
    "dubai_cpi": "https://data.dubai/en/l/724471",
}


def dataset_page(source_key: str, dataset: str) -> str:
    """The most specific page known for a dataset from a source."""
    if source_key in ("dubai_data_dld", "ddse_cpi") and dataset in DUBAI_DATA_PAGES:
        return DUBAI_DATA_PAGES[dataset]
    return SOURCES[source_key].homepage_url
