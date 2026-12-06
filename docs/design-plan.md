# PropIntel UAE: Phase 0 design plan

Status: v2, reviewed against the brief and the generic defaults named in
`frontend-design`. Section 12 records what changed from the first draft and why.
Where the brief and a skill disagree, the brief wins; where the brief is silent,
the skill wins.

## 1. Subject, audience and primary job

- **Subject.** Dubai property as recorded by the Dubai Land Department (DLD):
  registered sales, registered rental contracts (Ejari), valuations, projects,
  plus official CPI. Not listings, not asking prices.
- **Audience.** Individual and professional investors; analysts; recruiters and
  AI engineers evaluating the build.
- **Primary job.** Take an investor from "is this a sensible buy?" to an answer
  they can check: an estimated value with a range, the rent and yield that
  registered contracts support, the cash flow under their own assumptions, and
  the risks, with the source, period and sample size behind every figure.

## 2. Concept

**Registered, not asked.** The product's stance is evidential: it prices
property from deals that were actually registered. The visual language comes
from two places in the subject's world.

1. **The architect's massing model.** Developers and planners judge a district
   from white or frosted-acrylic massing models on a pale plinth, lit by soft
   daylight, read through shadow. That is exactly what light-mode 3D wants: the
   landing scene is a massing model of the market, where tower height is a
   measured metric, depth comes from contact shadows, and the one accent marks
   the community in focus. Architectural drawing conventions carry over:
   annotation tags, a scale note, and an honest "Schematic layout, not a map"
   label where a real plan would show a north arrow.
2. **The registry and the analyst's model.** Land registries and investment
   models share a discipline: every number has a provenance and a status.
   Financial modelling marks inputs in blue and formulas in black, sets
   estimates apart from actuals, and footnotes its sources. PropIntel turns that
   into a visible **evidence system** (section 7): each figure carries a marker
   for its kind (record, estimate, calculation, your assumption, interpretation)
   and a provenance stamp.

The memorable element on the landing page is the live massing model. In the
application it is the evidence system. Everything else stays quiet.

## 3. Colour

### Base palette

| Name | Hex | Role |
| --- | --- | --- |
| Pearl | `#FAF8F5` | Page background (`--bg`, from tokens.css) |
| Surface | `#FFFFFF` | Panels, tables, chart surfaces (`--surface`) |
| Limestone | `#F2EEE8` | Sunken areas, table header rows, the 3D plinth tint (`--muted`) |
| Ink | `#1B1F2A` | Primary text and record figures (`--ink`) |
| Gulf navy | `#1E3A5F` | The one accent (`--accent`): primary action, focus, selection, your assumptions, the focused tower |
| Sand | `#C9A46A` | Warm highlight (`--sand`): the plinth and ground, the Demo data ribbon. Never text, never a sole boundary (2.2:1) |

Supporting text tones (computed WCAG 2 ratios on Pearl):

| Token | Hex | Ratio on Pearl | Use |
| --- | --- | --- | --- |
| `--ink` | `#1B1F2A` | 15.5:1 | Headings, figures, body |
| `--ink-2` | `#4A5060` | 7.6:1 | Secondary text, labels, captions |
| `--ink-3` | `#6B7080` (changed from `#8A8F9C`) | 4.7:1 | Meta text, axis ticks. `#8A8F9C` measured 3.05:1 and failed AA |
| `--accent` | `#1E3A5F` | 11.3:1 | Links, primary button fill (white text 12.0:1) |
| `--sand-ink` | `#8A6A33` | 4.7:1 | The only sand tone allowed as text |

### Semantic scale (valuation signals and status)

The brief maps the scale to valuation signals: ok = below the estimated range,
warn = within it, risk = above it. Colour is never the only channel: every
signal carries an icon shape and a label.

| Signal | Fill / icon | Text tone | Shape | Label |
| --- | --- | --- | --- | --- |
| ok | `#3F8F6B` | `--ok-ink #2F6E52` (5.7:1) | Down triangle | Potentially undervalued: price below the estimated range |
| warn | `#C08A2E` | `--warn-ink #8A5F14` (5.3:1) | Diamond | Fairly priced: price within the estimated range |
| risk | `#B4454F` | `#B4454F` (5.1:1) | Up triangle | Potentially overpriced: price above the estimated range |

The three labels are the brief's wording, always followed by the range qualifier, for
example "Potentially undervalued: AED 1.42M is below the estimated range AED 1.55M to
1.78M (80% interval, 312 comparable sales)". A label is never shown alone, and when
there are too few comparable sales it is replaced by "Not enough comparable sales to
judge".

The ok and warn base hues fail AA as text (3.70:1 and 2.86:1), so text uses the
`-ink` variants. "Range" means the model's prediction interval; the tooltip says
so and repeats that this is not an official valuation. Status colours are
reserved: they never colour an ordinary chart series.

### Chart palette (validated, not eyeballed)

Derived from the brand hues and checked with the `dataviz` validator against the
white chart surface and the pearl page (light mode only; the brief rules out a
dark theme).

| Slot | Name | Hex | Notes |
| --- | --- | --- | --- |
| 1 | Gulf blue | `#3364A3` | Navy hue, lifted into the categorical lightness band |
| 2 | Sea teal | `#0E9A94` | |
| 3 | Copper | `#B87522` | Sand hue with enough chroma to carry identity |
| 4 | Plum | `#8B4486` | |
| 5 | Date-palm olive | `#76923B` | |

Validator results: all five inside OKLCH L 0.43 to 0.77, chroma at least 0.10,
worst adjacent colour-vision-deficiency ΔE 14.2 (target 8), worst normal-vision
ΔE 16.9 (floor 15), every slot at least 3:1 on white and pearl. The first three
slots also pass the all-pairs test, so scatter plots and maps use at most three
categorical series. Five slots cover the five-candidate comparison.

- **Sequential (magnitude, choropleth):** one navy hue, light to dark:
  `#DDE9F9 #BBD0EC #94B3DE #6D94C9 #4C76AE #32598C #1F406C`. Binned use starts
  at the third step (2.15:1 on white), validated as an ordinal ramp.
- **Diverging (price change, above or below a baseline):** navy arm
  `#2D568C #517CB5 #86A7D4 #BDCFE8`, neutral midpoint `#E9E7E5`, copper arm
  `#F2D5B9 #DDA46A #B87522 #8D4F00`.
- **Emphasis is the default form** for "this community against the rest": the
  focused series in Gulf blue, context in `--ink-3` at reduced opacity.
- Marks follow `dataviz`: 2px lines, bars at most 24px with 4px rounded data
  ends, 2px surface gaps, hairline solid gridlines, a legend for two or more
  series, selective direct labels, text never in the series colour, one y-axis
  only. A CPI-versus-price view indexes both series to 100 at a base period on
  one axis instead of using two axes.

## 4. Typography

**Pairing: Archivo (UI, headings, figures) with Newsreader (reading prose).
IBM Plex Sans Arabic for Arabic if it is added.**

- **Archivo** (variable: weight 100 to 900, width 62 to 125). Three reasons
  specific to this product:
  1. DLD area names are long ("Hadaeq Sheikh Mohammed Bin Rashid",
     "Mohammed Bin Rashid City - District One", "Al Barsha South Fourth"). The
     width axis lets table cells, axis labels and the 3D inspector condense a
     long name to about 75 width instead of truncating it.
  2. At width 112 to 125 the same family gives headings a wide, level,
     survey-plan character: the flat horizontals of a site plan rather than the
     tall glamour of developer brochures.
  3. It is a sturdy grotesque with lining figures for AED columns.
- **Newsreader** (variable optical size, text cuts only). Used only for prose
  meant to be read: AI interpretations, methodology, the "What PropIntel is and
  is not" section, report narrative. The serif is the commentary voice; the
  grotesque is the record voice, so an AI interpretation can never be mistaken
  for a figure. It is never used for display or for numbers.
- **Considered and rejected.** Geist and Inter (the tokens default, and the
  default of this whole product category). Dubai Font (the city's own bilingual
  face): it is the Dubai Government's identity, and an unofficial valuation
  tool must not borrow official authority. A high-contrast serif display on a
  warm pale page (a recognised generated-design cliché). Monospace for data
  labels (a template tell; tabular figures do the alignment job).
- **Scale** (px at a 16px root, from the traditional typographic scale):
  12, 14, 16, 18, 21, 24, 30, 36, 48, 60, 72.

| Role | Face and settings | Size / leading |
| --- | --- | --- |
| Hero headline | Archivo width 118, weight 620, tracking -0.015em | clamp(36px, 5.2vw, 72px) / 1.04 |
| Landing section heading | Archivo width 112, weight 600 | 36 to 48 / 1.1 |
| Page title (app) | Archivo width 108, weight 600 | 30 / 1.15 |
| Section heading | Archivo width 100, weight 600 | 21 to 24 / 1.2 |
| UI text, body | Archivo width 100, weight 400 | 16 / 1.45 |
| Dense UI, tables | Archivo width 100 (long names at 75 to 87), weight 400 | 14 / 1.35 |
| Meta, provenance | Archivo weight 450, tracking +0.01em | 12 to 13 / 1.35 |
| Standalone figure | Archivo weight 600, proportional figures | 30 to 48 / 1.0 |
| Figures in columns | Archivo, `tabular-nums lining-nums` | 14 to 16 |
| Reading prose | Newsreader optical size auto, weight 400 | 18 / 1.6, max 68ch |

Rules: sentence case everywhere; no all-caps labels and no tracked-out
eyebrows; line length under 80 characters (prose capped at 68ch); hierarchy
from weight, size and leading together; Arabic, if added, has no negative
tracking and 1.6 to 1.7 leading, with numbers kept LTR inside `<bdi>`.

Formats: `AED 1,420,000` in tables; `AED 1.42M` in compact contexts with the
full value in the accessible name; sizes in sq ft with a sq m toggle; yields
`6.4%`; signed changes `+3.1%`; date ranges as `Jan 2023 – Oct 2026`.

## 5. Surfaces, radius, elevation, spacing

Hierarchy is carried by material, not by one card style repeated.

| Layer | Material | Radius | Shadow |
| --- | --- | --- | --- |
| Page | Pearl | none | none |
| Panel (charts, ledgers, forms) | Surface white, 1px `--line` border | 14px (`--radius-card`) | none |
| Table | Inside a panel, row hairlines only | none inside | none |
| Input, button | Surface, inset border | 8px | none; press uses scale |
| Chip, tag, badge | Muted or tinted fill | 999px (`--radius-chip`) | none |
| Floating layer (inspector, popover, sheet, comparison tray, top bar over the canvas) | Glass: `rgba(255,255,255,0.62)` + blur 18px + saturate 140% | 20px | `--shadow-2` |
| Modal | Surface, scrim behind | 20px | `--shadow-2` |

- Glass is only for floating layers above content and is never stacked on glass.
  Under `prefers-reduced-transparency` it becomes solid Surface.
- Spacing: 4px base; steps 4, 8, 12, 16, 24, 32, 48, 64, 96.
- App grid: 12 columns, 24px gutters (16px on mobile), content max 1440px.
- Alignment: left-aligned, ragged right everywhere. Nothing multi-line is
  centred. Figures right-align in columns.
- Logical CSS properties only (`margin-inline-start`, `padding-inline`,
  `inset-inline-end`) so RTL is possible later without rewrites.

## 6. Layout

### Landing page, desktop

```
+--------------------------------------------------------------------------+
| PropIntel UAE              Market  Valuation  Agents  Returns    Sign in |
+--------------------------------------------------------------------------+
| [Demo data] Sample scenarios, not DLD records. Real data replaces them.  |
|                                                                          |
|  Judge Dubai property by            .  |   |  .                          |
|  registered deals, not asking       |  || ||| |  .    massing model:     |
|  prices.                         .  ||||||||| || |    instanced frosted   |
|                                  |__|||||||||||||_|_  towers on a sand     |
|  Estimates of value, rent and   /__________________/  plinth; canvas is    |
|  yield built from Dubai Land                          full-bleed and       |
|  Department records. Every       +----------------------------+ clear    |
|  figure shows its source,        | Tower height  [Price/sq ft]|          |
|  period and sample size.         | Period        <from data>  |          |
|                                  | Schematic layout, not a map|          |
|  [Explore the market]            | View as table              |          |
|   Run a yield calculation        +----------------------------+          |
|                                         +-------------------------+      |
|                       on click -------> | Inspector (glass)       |      |
|                                         | Community name          |      |
|                                         | Record: median, n, period|     |
|                                         | Source and version      |      |
|                                         | [Open in Explorer]      |      |
|                                         +-------------------------+      |
+--------------------------------------------------------------------------+
| Every figure starts as a registered record   (pinned; scroll scrubs)     |
|   1 Raw  ->  2 Validated  ->  3 Cleaned  ->  4 Stored                    |
|   live dataset names, coverage dates and row counts; link to Data Sources|
+--------------------------------------------------------------------------+
| See how an estimate compares with the deals around it                    |
|   [Community]  price vs size scatter (records) | estimate, interval,     |
|                with the estimate and its range  | SHAP factors, n comps   |
+--------------------------------------------------------------------------+
| Five agents, each limited to the data it can read                        |
|   3D graph: agent, tool and data nodes by shape | node explainer         |
|   View as list                                                           |
+--------------------------------------------------------------------------+
| Test the yield before you commit                                         |
|   sliders, each labelled "Your assumption" or   | gross yield, net yield,|
|   "Historical record"                           | monthly cash flow      |
+--------------------------------------------------------------------------+
| How it is built: architecture diagram, model evaluation from eval files  |
| What PropIntel is and is not                                             |
| [Explore the market]                                                     |
| Footer: sources, licences, disclaimer                                    |
+--------------------------------------------------------------------------+
```

Text column spans 5 of 12 columns, left-aligned. The headline is static text so
it paints first (LCP); the scene loads behind a real poster capture.

### Landing page, mobile

```
+---------------------------+
| PropIntel UAE        Menu |
| [Demo data] Sample data   |
|                           |
| Judge Dubai property by   |
| registered deals, not     |
| asking prices.            |
|                           |
| Estimates of value, rent  |
| and yield from DLD        |
| records, with sources.    |
|                           |
| [Explore the market]      |
|  Run a yield calculation  |
| +-----------------------+ |
| | Massing model (4:5)   | |
| | poster first; fewer   | |
| | towers; no post FX    | |
| +-----------------------+ |
| Tower height [Price/sqft] |
| Period <from data>        |
| Schematic layout, not map |
| View as table             |
+---------------------------+
  Tapping a tower opens the
  inspector as a bottom sheet.
```

### Application shell, desktop

```
+---------------+----------------------------------------------------------+
| PropIntel UAE | Investment Explorer            [Data to <month>]  [User] |
|               | Find communities that fit a budget and a yield target.  |
| Market        +----------------------------------------------------------+
|  Overview     |                                                          |
|  Investment   |                    page content                          |
|   Explorer    |                                                          |
|  Market       |                                                          |
|   Intelligence|                                                          |
|  Inflation    |                                                          |
|   Analysis    |                                                          |
| Analyse       |                                                          |
|  AI Property  |                                                          |
|   Analyst     |                                                          |
|  Property     |                                                          |
|   Valuation   |                                                          |
|  Rental Yield |                                                          |
|   Calculator  |                                                          |
|  Portfolio    |                                                          |
|   Simulator   |                                                          |
| Output        |                                                          |
|  Reports      |                                                          |
| Data          |                                                          |
|  Data Sources |                                                          |
|  Admin Data   |                                                          |
|   Management  |  (admin role only)                                       |
+---------------+----------------------------------------------------------+
```

Nav rail 248px, collapsible to 64px. Group labels are plain sentence-case words,
not eyebrows. The "Data to <month>" chip is the dataset coverage indicator; it
opens a popover with earliest date, latest date, rows and retrieval date per
dataset. In demo mode a "Demo data" chip sits beside it.

### Application shell, mobile

```
+---------------------------+
| Menu  Overview  [Data to] |  <- padded by safe-area-inset-top
+---------------------------+
| Registered sales and      |
| rents in Dubai.           |
| Period <from> to <to>     |
|                           |
| Figure ledger (rows)      |
| Charts, one column, each  |
| with "View as table"      |
|                           |
+---------------------------+
| Comparison (2)       Open |  <- tray, safe-area-inset-bottom
+---------------------------+
```

Menu opens the navigation as a side drawer; the comparison tray opens as a
bottom sheet. App shell height uses `100dvh`; the landing hero uses `100svh`.

### Overview: the figure ledger

```
+--------------------------------------------------------------------------+
| Overview                              Period <from> to <to>   [Change]   |
| Registered sales and rents in Dubai, from the imported DLD datasets.    |
+--------------------------------------------------------------------------+
| Figure                          Value            Sample        Kind      |
| Sales transactions recorded     <n>              all           Record    |
| Total transaction value         AED <value>      all           Record    |
| Median transaction price        AED <value>      <n> sales     Record    |
| Median price per sq ft          AED <value>      <n> sales     Record    |
| Rental contracts registered     <n>              all           Record    |
| Median annual rent              AED <value>      <n> contracts Record    |
| Average gross rental yield      <value>%         <n> segments  Calculated|
+--------------------------------------------------------------------------+
| Transactions per month (line)          | Top communities (ranked bars)   |
| Property type split (segmented bar)    | Coverage per dataset            |
+--------------------------------------------------------------------------+
```

Instead of a bento grid of big-number cards, the headline figures form one
ledger: aligned tabular figures, each with its kind, sample and period, the
source in a popover. Charts sit below in panels.

### Investment Explorer: three zones

```
+----------+-------------------------------------+-------------------------+
| Filters  | [Map | Table]              [Sort]   | Inspector (glass)       |
| Emirate  |                                     | Community name          |
| Community|  community choropleth, sequential   | Record: median price    |
| Type     |  navy bins with a legend            | Estimate: value, range  |
| Bedrooms |                                     | Calculated: gross yield |
| Budget   +-------------------------------------+ Sample, period, source  |
| Min yield|  Results: community and segment     | [Add to comparison]     |
| Size     |  rows, virtualised, sortable,       |                         |
| Period   |  no motion                          |                         |
+----------+-------------------------------------+-------------------------+
| Comparison tray  [A x] [B x] [C x] [ + ] [ + ]           [Compare 3]     |
+--------------------------------------------------------------------------+
```

Filter rail 280px (a sheet on mobile), inspector 360px (a bottom sheet on
mobile). Results are communities and segments supported by data, never
individual listings, and the page says so.

## 7. The evidence system

Every figure in the product belongs to one of five kinds. The kind is shown by a
small shape and a label, never by colour alone, and the same treatment is used in
the app, the AI analyst, the PDF report and the API (`kind` field).

| Kind | Marker | Label | Typographic treatment |
| --- | --- | --- | --- |
| Official record (and plain statistics of records: counts, sums, medians) | Filled square | Record | Ink, upright |
| Model prediction | Hollow circle | Estimate | Upright, always with its range; estimate rows sit in a lighter tint |
| Deterministic calculation | Two bars (equals) | Calculated | Ink, upright, formula on demand |
| User-defined assumption | Dashed square | Your assumption | Gulf navy figure (the blue-input convention), dashed underline when editable |
| AI-generated interpretation | Quote mark | Interpretation | Newsreader prose with an inline-start rule |

Plus one state: **Demo data**, a sand chip with the words "Demo data", shown
anywhere a figure comes from the bundled sample scenarios.

The **provenance stamp** replaces dot-joined meta strings. It is a compact
two-column list (Source, Period, Sample, Version, Retrieved) that shows inline
in dense form and expands in a popover on click or focus, never on hover only.

## 8. Motion

Tokens (shared CSS variables and a `motion/` module):

| Token | Value |
| --- | --- |
| `--ease-out` | `cubic-bezier(0.23, 1, 0.32, 1)` |
| `--ease-in-out` | `cubic-bezier(0.77, 0, 0.175, 1)` |
| `--ease-drawer` | `cubic-bezier(0.32, 0.72, 0, 1)` |
| `--dur-press` | 120ms |
| `--dur-popover` | 160ms (exit 120ms) |
| `--dur-panel` | 240ms (exit 180ms) |
| `--dur-sheet` | 500ms edge sheet, 200ms floating |
| UI spring (Motion) | `{ stiffness: 380, damping: 32 }` |

### Application screens: calm

| What | Frequency | Purpose | Tool and properties | Reduced motion |
| --- | --- | --- | --- | --- |
| Press on buttons, chips, tray items | Tens per day | Feedback | CSS `:active`, `scale(0.97)`, 120ms ease-out | Colour change only |
| Popover, menu, select | Occasional | Spatial consistency | Base UI + CSS, opacity and `scale(0.97)` from the trigger's origin | Opacity only |
| Tooltip | Frequent | Feedback | Opacity 120ms; instant after the first | Instant |
| Inspector panel | Occasional | Spatial consistency | Motion: opacity, 12px slide from its edge, `scale(0.98)`, blur 4px to 0 | Opacity 120ms |
| Bottom sheet, nav drawer | Occasional | Spatial consistency; gesture | Base UI Drawer, transform; 1:1 drag, velocity-aware release | Opacity 150ms |
| "How the AI reached this" expander | Occasional | Prevent a jarring jump | CSS grid rows 0fr to 1fr, 200ms | Instant |
| Toasts | Occasional | Feedback | Sonner defaults | Sonner handles it |

No animation, by rule: route changes, tables (sort, filter, paginate), filters,
chart data updates (Recharts `isAnimationActive={false}`), changing figures (no
count-ups), keyboard-triggered actions, the command palette, AI text streaming
(tokens appear as they arrive, no typewriter effect). Refetches hold the previous
render at reduced opacity instead of flashing skeletons.

### Landing page: one orchestrated moment, then calm

| What | Purpose | Treatment | Reduced motion |
| --- | --- | --- | --- |
| Towers rise | The one orchestrated moment: shows the market as heights | Lead: the tower field rises in a wave outward from the busiest community, 700ms per tower on an ease-out curve, delays by distance band with shrinking gaps, total under 1.6s. Headline and controls are already there (one entrance per container). | Towers render at final height |
| Idle rotation | Ambient depth | 0.15 rad/s after the wave; pauses on pointer or keyboard interaction and when off-screen | Off |
| Hover label | Feedback | HTML label, opacity 120ms | Instant |
| Focus a community | Spatial consistency | GSAP camera and target tween, 0.9s `power3.inOut`; inspector opens with the panel transition | Camera jumps; inspector fades in 120ms |
| Evidence pipeline | Explanation | GSAP ScrollTrigger, pinned, scroll scrubs records through the four stages | Static four-step diagram |
| Agent graph | Explanation | Particles only on the focused path | No particles |
| Smooth scrolling | Continuity for scrubbed sections | Lenis, landing page only | Native scrolling |

No fade-and-rise reveal on every section: the story sections that are not the
pipeline simply exist and respond to input.

## 9. The massing model (3D rules and budget)

- Canvas: `alpha: true`, transparent clear so Pearl shows through; `dpr` capped at
  `[1, 1.75]`.
- Towers: one `InstancedMesh`, shared geometry and material. Frosted acrylic:
  `MeshPhysicalMaterial`, transmission 0.6 to 0.9, roughness 0.2, thickness 0.5.
  The focused tower takes Gulf navy with a faint emissive; bloom at most 0.15 and
  only on that emissive.
- Plinth and ground: matte `MeshStandardMaterial` in a sand-tinted limestone.
- Light: `Environment` preset city at 0.4, one soft directional light,
  `ContactShadows` (opacity 0.25, blur 2.5), subtle N8AO, SMAA.
- Height encodes one metric at a time, chosen in the control: median price per
  sq ft (linear scale) or transaction volume (square-root scale, stated in the
  control). Footprints are uniform so they encode nothing.
- Layout: community centroids from licensed boundaries when available, with a
  north arrow and a scale note; until then a schematic grid ordered by name and
  the visible label "Schematic layout, not a map".
- Keyboard: a visually hidden list of community buttons in DOM order; Tab moves
  focus, Enter focuses the tower, and the focus ring is mirrored in 3D.
- "View as table" shows the same data the towers encode.
- Budget: 60 fps on an M-series laptop, at least 45 fps on a mid-range Android
  phone; Lighthouse Performance 90+ and Accessibility 95+. The canvas is a
  dynamic import (`ssr: false`) behind a real poster capture; frame loop on
  demand when idle or off-screen; everything disposed on unmount. Capability
  checks (not user-agent sniffing) drop transmission, N8AO and bloom, and cut the
  instance count, on small or low-power devices. No WebGL or reduced motion means
  poster plus table.
- Measurement honesty: this build machine is a Windows laptop (Intel i7 with an
  RTX 4060). Frame rates measured here are reported as such; M-series and
  Android figures are reported only if measured on that hardware.

## 10. Accessibility and mobile baseline

- Visible focus: 2px solid Gulf navy outline with 2px offset, on Pearl and glass.
- Every chart and 3D view has a table alternative; tooltips never gate a value.
- Touch targets at least 44 by 44px; inputs at 16px so iOS does not zoom.
- `viewport-fit=cover` with `env(safe-area-inset-*)` on the top bar, the tray,
  sheets and toasts; `theme-color` set to Pearl.
- Hover styles only inside `@media (hover: hover) and (pointer: fine)`; press
  feedback on `:active`; `touch-action: manipulation` on controls.
- `overscroll-behavior: none` on the root, `contain` on sheets and inner scrollers.
- Reduced motion and reduced transparency respected as described above.

## 11. Library choices (checked with `pick-ui-library`)

| Need | Pick | Source |
| --- | --- | --- |
| Dialogs, popovers, menus, selects, tabs, sliders, tooltips | Base UI | curated list |
| Drawers and bottom sheets | Base UI Drawer | curated list |
| Toasts | Sonner | curated list and brief |
| Command menu (jump to a community or page) | cmdk | curated list |
| Charts | Recharts with token colours | curated list and brief |
| Long tables | react-virtuoso | curated list |
| Shared client state (filters, comparison tray) | zustand | curated list |
| Class names and variants | clsx and cva | curated list |
| UI motion | Motion | curated list and brief |
| Map | MapLibre GL JS 6 (changed from Leaflet during Phase 5) | open source, no key; renders the 3D building extrusions Leaflet cannot. Basemap: OpenFreeMap positron (no key). The tile worker is served from `public/vendor` (`scripts/copy-maplibre-worker.mjs`) |
| Landing 3D, graph, scroll story | three, R3F, drei, postprocessing, react-force-graph-3d, three-spritetext, GSAP ScrollTrigger, Lenis | brief; landing page only, never imported by app screens |

Not used: NumberFlow (no animated figures in the app), next-themes (light only),
a table library (sorting is simple and server-side for large sets).

## 12. Review: what changed from the first draft, and why

The first draft was reviewed against the brief and the generic defaults listed
in `frontend-design`. As a calibration test, the same review asked what a
generic answer to "an AI real-estate analytics SaaS in light mode" looks like:
Inter, a blue accent, big-number KPI cards with green deltas, glass on every
card, and a glowing 3D city. Every row below moved the plan away from that.

| # | First draft | Problem found | Revision |
| --- | --- | --- | --- |
| 1 | Geist for everything (the tokens default) | The brief asks for a deliberate pairing; Geist and Inter are this category's default | Archivo and Newsreader with distinct roles (section 4) |
| 2 | Dubai Font, the city's bilingual typeface | It is the Dubai Government's identity; an unofficial valuation tool must not look official | Rejected |
| 3 | Provenance as a dot-joined meta string (source, period, sample) | Named as template chrome by `frontend-design`; hard to scan | Labelled provenance stamp (section 7) |
| 4 | Overview as a bento grid of big-number cards (light-3d section 5) | Big number plus small label is the default treatment; identical cards are the SaaS-card kit | One figure ledger with kind, sample and period, charts in panels |
| 5 | Monospace for figures and data labels | A template tell; tabular figures do the alignment | Archivo tabular figures in columns, proportional for standalone figures (`dataviz`) |
| 6 | Kinetic bilingual headline and a "Load demo" CTA (light-3d section 5) | The brief fixes the CTAs and makes the tower rise the one orchestrated moment; an animated headline delays LCP; an Arabic line without an Arabic product is decoration | Static headline, the brief's CTAs; RTL-ready, Arabic deferred |
| 7 | Scroll story numbered 01 to 04 with fade-up reveals | The sections are not a sequence; fade-up on every section reads as generated | No section numbers; numbering only inside the evidence pipeline, which is a real sequence |
| 8 | Navy on headings, links, chart series and icons | An accent used everywhere means nothing | Navy for primary action, focus and selection, your assumptions, the focused tower |
| 9 | Glass on every card | Translucency is for floating layers; glass on glass loses legibility and costs GPU | Opaque panels; glass only on floating layers |
| 10 | 14px radius and one shadow everywhere | The brief forbids one radius and one shadow regardless of hierarchy | Radius and elevation by layer (section 5) |
| 11 | `--ink-3 #8A8F9C` for meta text | 3.05:1 on Pearl fails WCAG AA | `#6B7080`, 4.7:1 |
| 12 | ok and warn hues as text | 3.70:1 and 2.86:1 fail AA | `-ink` text variants; base hues for fills and icons with labels |
| 13 | "Undervalued" and "Overpriced" badges | Overclaims; the model can only place a price against its own range | "Below, within or above estimated range", with shape and the interval explained |
| 14 | "Explore the market" followed by an arrow glyph | Arrows appended to CTAs are a template tell | Verb labels only |
| 15 | Recharts default colours | The brief bans default colours; categorical colour must be validated | Brand-derived palette, validated (section 3) |
| 16 | CPI and median price on one chart with two y-axes | Dual axes invent correlations (`dataviz`) | Both indexed to 100 at a base period on one axis, or two aligned charts |
| 17 | Hatched texture as the Demo data marker in charts | `dataviz`: texture is opt-in for accessibility and print, never decorative | Demo data is a labelled chip and a chart-title note |

## 12b. Fixes from the design review (blockers for Phase 5)

### Hero variants and the picker: STOP for a choice

**Decided 2026-12-06: "Real city".** Three variants were built (Skyline, a schematic massing
model; Real city, the Downtown Dubai flyover; Orbit, communities on a ranked ring). The user
chose Real city. It is now the landing hero (`frontend/src/components/hero/`); the prototype
surface and the three.js dependencies were removed. Screenshots of all three remain in
`docs/screenshots/hero-*.jpg`.

Phase 5 builds **three hero variants**, using the prototype skill, behind a picker
(`?hero=a|b|c` plus a small floating switcher that is visible only in preview builds). No
variant becomes the default until the user chooses one, so the build **stops after the
variants are built** and waits.

| Variant | Idea | What it shows | Risk |
| --- | --- | --- | --- |
| A. Massing model | Schematic towers rise on a sand plinth (section 9) | Communities as heights: median price per sq ft from DLD records, or Demo data | Abstract: readers must learn the encoding |
| B. Real-city flyover | A slow camera over Dubai's actual buildings, using the 3D property map (Overture buildings, OpenFreeMap) | Real skyline. Buildings with linked DLD records glow copper. One labelled figure follows the camera | Heavier to load; heights are labelled by basis (published, estimated, unknown) |
| C. Editorial ledger | No 3D. A large typographic figure ledger with sparklines, each figure with its source line | Three headline figures: median price per sq ft, gross yield and sales volume, each with period and sample size | Least spectacular, fastest and most accessible |

All three share the same headline, calls to action and Demo data banner, so the
comparison is about the visual idea only.

### Agent graph: a table that works on its own

The agent graph (react-force-graph-3d) is explanation, not the only way to read the
pipeline. A "View as table" control sits next to it. The table is the default when
reduced motion is on, when WebGL is unavailable, or on small screens. The table:

| Column | Content |
| --- | --- |
| Step | 1 to 5, in run order |
| Agent | Data, Market, Valuation, Risk, Report |
| Input | What it received (for example "12 sales in JVC, 2025-Q3") |
| Output | What it produced, with its evidence kind (record, calculated, estimate) |
| Tools used | Deterministic finance engine, valuation model v1.0, and so on |
| Status | Done, skipped with the reason, or failed with the reason |

Keyboard: the graph's nodes are reachable with Tab in step order. Enter opens the same
row details the table shows. Esc returns to the graph. Screen readers get the table, and the
canvas is `aria-hidden` with a text summary.

### The 3D property map (new page)

`/explore/map` takes over the prototype in `prototypes/property-map/` (see
`docs/3d-property-map-plan.md`). It uses the same panel styles as the Investment Explorer.
Each figure carries an evidence label, and the panel says "no licensed listings source"
rather than showing availability it does not have.

## 13. To verify during the build

- Archivo's `tnum` and `lnum` features in the Google Fonts variable build; if
  missing, switch figures to a family that has them and note it here.
- Contrast of every token pair in the final CSS, by script, plus axe in Playwright.
- The schematic-versus-licensed layout switch for the massing model, once the
  boundary licence check (Phase 2) completes.
