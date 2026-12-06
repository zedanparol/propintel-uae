"""Render ReportData as an A4 PDF (reportlab, charts with matplotlib).

Light, calm layout in the product's colours. Every figure carries its kind in words (record,
estimate, calculated, assumption), and every page carries the disclaimer line and page number.
"""

from __future__ import annotations

import io

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.enums import TA_LEFT  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet  # noqa: E402
from reportlab.lib.units import mm  # noqa: E402
from reportlab.platypus import (  # noqa: E402
    Image,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.reports.gather import ReportData  # noqa: E402

INK = colors.HexColor("#1B1F2A")
INK2 = colors.HexColor("#4A5060")
INK3 = colors.HexColor("#6B7080")
NAVY = colors.HexColor("#1E3A5F")
LINE = colors.HexColor("#E4DED4")
MUTED = colors.HexColor("#F2EEE8")
SAND_INK = colors.HexColor("#8A6A33")
RISK = {"serious": colors.HexColor("#B4454F"), "warning": colors.HexColor("#8A5F14"), "note": INK2}
SERIES = ["#3364A3", "#0E9A94", "#B87522", "#8B4486"]

_base = getSampleStyleSheet()
H1 = ParagraphStyle(
    "h1", parent=_base["Heading1"], fontName="Helvetica-Bold", fontSize=20, leading=24, textColor=INK, spaceAfter=4
)
H2 = ParagraphStyle(
    "h2",
    parent=_base["Heading2"],
    fontName="Helvetica-Bold",
    fontSize=13,
    leading=17,
    textColor=INK,
    spaceBefore=12,
    spaceAfter=6,
)
BODY = ParagraphStyle(
    "body",
    parent=_base["BodyText"],
    fontName="Helvetica",
    fontSize=9.5,
    leading=13.5,
    textColor=INK2,
    alignment=TA_LEFT,
)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=8, leading=11, textColor=INK3)
CELL = ParagraphStyle("cell", parent=BODY, fontSize=8.5, leading=11, textColor=INK)
CELL_R = ParagraphStyle("cellr", parent=CELL, alignment=2)
NOTE = ParagraphStyle("note", parent=BODY, textColor=SAND_INK)

PAGE_W = A4[0] - 36 * mm


def aed(v: float | None) -> str:
    return "—" if v is None else f"AED {v:,.0f}"


def pct(v: float | None) -> str:
    return "—" if v is None else f"{v:,.2f}%"


def _table(rows: list[list], widths: list[float], header: bool = True, right: set[int] | None = None) -> Table:
    right = right or set()
    data = [
        [
            Paragraph(str(c), CELL_R if j in right else CELL) if not isinstance(c, Paragraph) else c
            for j, c in enumerate(r)
        ]
        for r in rows
    ]
    t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
    style = [
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), MUTED), ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold")]
    t.setStyle(TableStyle(style))
    return t


def _chart(draw, height_in: float = 2.4) -> Image:
    fig, ax = plt.subplots(figsize=(6.8, height_in), dpi=200)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#C9C4BA")
    ax.tick_params(colors="#6B7080", labelsize=7)
    ax.grid(axis="y", color="#EAE5DD", linewidth=0.6)
    ax.set_axisbelow(True)
    draw(ax)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    buf.seek(0)
    img = Image(buf)
    scale = PAGE_W / img.drawWidth
    img.drawWidth, img.drawHeight = PAGE_W, img.drawHeight * scale
    return img


def _kind(k: str) -> str:
    return {
        "record": "Record",
        "estimate": "Estimate",
        "calculated": "Calculated",
        "assumption": "Your assumption",
    }.get(k, k)


def _footer(text: str):
    def draw(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(INK3)
        canvas.drawString(18 * mm, 10 * mm, text)
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")
        canvas.setStrokeColor(LINE)
        canvas.line(18 * mm, 13 * mm, A4[0] - 18 * mm, 13 * mm)
        canvas.restoreState()

    return draw


def render(d: ReportData) -> bytes:
    r, i, p = d.result, d.inputs, d.property
    when = d.generated_at.strftime("%d %B %Y, %H:%M UTC")
    story: list = []

    title = (
        p.title
        or " · ".join(
            x
            for x in [
                p.community,
                p.property_type
                and (f"{p.bedrooms} bed {p.property_type}" if p.bedrooms is not None else p.property_type),
            ]
            if x
        )
        or "Investment scenario"
    )
    story += [
        Paragraph("PropIntel UAE · Investment analysis report", SMALL),
        Paragraph(title, H1),
        Paragraph(f"Generated {when}. {d.disclaimer}", SMALL),
        Spacer(1, 8),
    ]

    # 1. Investment summary
    story.append(Paragraph("1. Investment summary", H2))
    summary = [
        ["Figure", "Value", "Kind"],
        ["Purchase price", aed(i.purchase_price_aed), _kind(d.input_kinds.get("purchase_price_aed", "assumption"))],
        ["Annual rent", aed(i.annual_rent_aed), _kind(d.input_kinds.get("annual_rent_aed", "assumption"))],
        ["Gross rental yield", pct(r.gross_yield_pct), "Calculated"],
        ["Net rental yield", pct(r.net_yield_pct), "Calculated"],
        ["Monthly cash flow, year 1", aed(r.monthly_cash_flow_aed), "Calculated"],
        [
            f"Estimated total return over {i.holding_years} years",
            f"{aed(r.total_return_aed)} ({pct(r.total_return_pct)})",
            "Calculated",
        ],
    ]
    if d.valuation.available:
        summary.insert(3, ["Model estimate of value", aed(d.valuation.data["value_aed"]), "Estimate"])
    story.append(_table(summary, [PAGE_W * 0.5, PAGE_W * 0.3, PAGE_W * 0.2], right={1}))
    if d.signal:
        story += [Spacer(1, 6), Paragraph(f"<b>{d.signal['label']}:</b> {d.signal['text']}", BODY)]
    serious = [x for x in d.risks if x.level == "serious"]
    if serious:
        story += [Spacer(1, 4), Paragraph("<b>Main risk:</b> " + serious[0].detail, NOTE)]

    # 2. Property details
    story.append(Paragraph("2. Property details", H2))
    story.append(
        _table(
            [
                ["Community", p.community or "Not given"],
                ["Property type", p.property_type or "Not given"],
                [
                    "Bedrooms",
                    "Studio" if p.bedrooms == 0 else (str(p.bedrooms) if p.bedrooms is not None else "Not given"),
                ],
                ["Size", f"{p.size_sqft:,.0f} sq ft" if p.size_sqft else "Not given"],
            ],
            [PAGE_W * 0.35, PAGE_W * 0.65],
            header=False,
        )
    )

    # 3. Comparable historical transactions
    story.append(Paragraph("3. Comparable historical transactions", H2))
    c = d.comparables
    if c.available:
        story.append(
            Paragraph(
                f"{c.data['count']} market sales of this segment, {c.data['period'][0]} to {c.data['period'][1]} "
                f"(DLD records). Median price {aed(c.data['median_price_aed'])}, median per sq ft "
                f"{aed(c.data['median_price_per_sqft'])}.",
                BODY,
            )
        )
        if c.reason:
            story.append(Paragraph(c.reason, NOTE))
        rows = [["Date", "Type", "Size (sq ft)", "Price", "AED / sq ft"]] + [
            [
                x["date"],
                x["type"],
                "—" if x["size_sqft"] is None else f"{x['size_sqft']:,.0f}",
                aed(x["price_aed"]),
                "—" if x["price_per_sqft"] is None else f"{x['price_per_sqft']:,.0f}",
            ]
            for x in c.data["rows"]
        ]
        story += [
            Spacer(1, 4),
            _table(rows, [PAGE_W * 0.16, PAGE_W * 0.26, PAGE_W * 0.16, PAGE_W * 0.24, PAGE_W * 0.18], right={2, 3, 4}),
        ]
        story.append(Paragraph(f"Source: {c.data['source']}, version {c.data['version']}.", SMALL))
    else:
        story.append(Paragraph(f"Not available. {c.reason}", NOTE))

    # 4. Estimated valuation
    story.append(Paragraph("4. Estimated valuation", H2))
    v = d.valuation
    if v.available:
        rng = v.data["interval"]
        story.append(
            Paragraph(
                f"Model estimate {aed(v.data['value_aed'])} (AED {v.data['price_per_sqft']:,.0f} per sq ft), "
                + (
                    f"{rng['level']:.0%} range {aed(rng['value_low_aed'])} to {aed(rng['value_high_aed'])}. "
                    if rng
                    else f"{v.data['interval_note']} "
                )
                + f"Reliability {v.data['reliability']}, {v.data['comparable_sales']} "
                f"comparable sales, as of {v.data['as_of']}. "
                "An estimate, not an official valuation.",
                BODY,
            )
        )
        if v.data["factors"]:
            story.append(
                _table(
                    [["Main factor", "Effect"]]
                    + [[f["factor"], f"{f['direction']} {abs(f['effect_pct'])}%"] for f in v.data["factors"]],
                    [PAGE_W * 0.6, PAGE_W * 0.4],
                )
            )
    else:
        story.append(Paragraph(f"Not available. {v.reason}", NOTE))

    # 5. Rental analysis
    story.append(Paragraph("5. Rental analysis", H2))
    rs = d.rents
    if rs.available:
        story.append(
            Paragraph(
                f"{rs.data['count']} registered contracts for this segment, "
                f"{rs.data['period'][0]} to {rs.data['period'][1]}: "
                f"median annual rent {aed(rs.data['median_annual_rent_aed'])}, "
                f"middle half {aed(rs.data['p25'])} to {aed(rs.data['p75'])} "
                f"(DLD records). Your rent: {aed(i.annual_rent_aed)}.",
                BODY,
            )
        )
    else:
        story.append(Paragraph(f"Your rent of {aed(i.annual_rent_aed)} a year is an assumption. {rs.reason}", NOTE))

    # 6. Gross and net yield
    story.append(Paragraph("6. Gross and net yield", H2))
    story.append(
        _table(
            [
                ["Figure", "Value", "Formula"],
                ["Gross rental yield", pct(r.gross_yield_pct), "annual rent / purchase price x 100"],
                [
                    "Net rental yield",
                    pct(r.net_yield_pct),
                    "(rent collected after vacancy - operating expenses) / total acquisition cost x 100",
                ],
                [
                    "Total acquisition cost",
                    aed(r.total_acquisition_cost_aed),
                    "purchase price + acquisition costs + loan fees",
                ],
                [
                    "Operating expenses, year 1",
                    aed(r.operating_expenses_aed),
                    "service charges + maintenance + other + management fee",
                ],
                [
                    "Break-even occupancy",
                    pct(r.break_even_occupancy_pct),
                    "(fixed expenses + debt service) / (rent x (1 - management rate)) x 100",
                ],
                [
                    "Cash-on-cash return",
                    pct(r.cash_on_cash_return_pct) if r.cash_on_cash_return_pct is not None else "Only with a loan",
                    "year-1 cash flow / equity invested x 100",
                ],
            ],
            [PAGE_W * 0.3, PAGE_W * 0.2, PAGE_W * 0.5],
            right={1},
        )
    )

    # 7. Financial assumptions
    story.append(Paragraph("7. Financial assumptions", H2))
    f = i.financing
    assumptions = [
        ["Input", "Value", "Kind"],
        ["Purchase price", aed(i.purchase_price_aed), _kind(d.input_kinds.get("purchase_price_aed", "assumption"))],
        ["Annual rent", aed(i.annual_rent_aed), _kind(d.input_kinds.get("annual_rent_aed", "assumption"))],
        ["Vacancy", pct(i.vacancy_rate * 100), "Your assumption"],
        ["Service charges per year", aed(i.service_charges_aed), "Your assumption"],
        ["Maintenance per year", aed(i.maintenance_aed), "Your assumption"],
        ["Management fee", pct(i.management_fee_rate * 100), "Your assumption"],
        ["Acquisition costs", aed(i.acquisition_costs_aed), "Your assumption"],
        ["Rent growth a year", pct(i.rent_growth_rate * 100), "Your assumption"],
        ["Capital growth a year", pct(i.appreciation_rate * 100), "Your assumption"],
        ["Selling costs", pct(i.selling_cost_rate * 100), "Your assumption"],
        ["Holding period", f"{i.holding_years} years", "Your assumption"],
        [
            "Financing",
            f"{aed(f.loan_amount_aed)} at {f.interest_rate_annual * 100:.2f}% over {f.term_years} years"
            if f
            else "Cash purchase",
            "Your assumption",
        ],
    ]
    story.append(_table(assumptions, [PAGE_W * 0.45, PAGE_W * 0.33, PAGE_W * 0.22], right={1}))

    # 8. Scenario
    story.append(PageBreak())
    story.append(Paragraph(f"8. {i.holding_years}-year scenario", H2))
    proj = r.projection
    years = [y.year for y in proj]

    def draw_scenario(ax):
        ax.plot(
            years,
            [y.cash_flow_aed for y in proj],
            color=SERIES[0],
            linewidth=2,
            marker="o",
            markersize=4,
            label="Cash flow per year",
        )
        ax.plot(
            years,
            [y.cumulative_cash_flow_aed for y in proj],
            color=SERIES[1],
            linewidth=2,
            marker="o",
            markersize=4,
            label="Cumulative cash flow",
        )
        ax.axhline(0, color="#6B7080", linewidth=0.8)
        ax.set_xticks(years)
        ax.set_xlabel("Year", fontsize=7, color="#6B7080")
        ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v / 1000:,.0f}k"))
        ax.legend(fontsize=7, frameon=False)

    story.append(_chart(draw_scenario))
    rows = [["Year", "Rent collected", "Expenses", "Debt service", "Cash flow", "Cumulative", "Property value"]] + [
        [
            str(y.year),
            aed(y.rent_collected_aed),
            aed(y.operating_expenses_aed),
            aed(y.debt_service_aed),
            aed(y.cash_flow_aed),
            aed(y.cumulative_cash_flow_aed),
            aed(y.property_value_aed),
        ]
        for y in proj
    ]
    story.append(_table(rows, [PAGE_W * 0.08] + [PAGE_W * 0.153] * 6, right={1, 2, 3, 4, 5, 6}))
    story.append(
        Paragraph(
            f"Calculated by the PropIntel finance engine. Exit value {aed(r.exit_value_aed)}, net sale proceeds "
            f"{aed(r.net_sale_proceeds_aed)}, total return {aed(r.total_return_aed)}. "
            f"Arithmetic on the assumptions above, not a forecast.",
            SMALL,
        )
    )

    # 9. Market trends
    story.append(Paragraph("9. Market trends", H2))
    t = d.trend
    if t.available:
        pts = t.data["points"]

        def draw_trend(ax):
            ax.plot([x["period"] for x in pts], [x["median_price_per_sqft"] for x in pts], color=SERIES[0], linewidth=2)
            ax.tick_params(axis="x", rotation=45)
            ax.set_ylabel("AED per sq ft", fontsize=7, color="#6B7080")

        story += [
            Paragraph(f"Median price per sq ft by quarter, {p.community} (DLD records).", BODY),
            _chart(draw_trend, 2.2),
        ]
    else:
        story.append(Paragraph(f"Property price history not available. {t.reason}", NOTE))
    cp = d.cpi
    if cp.available:
        pts = cp.data["points"]

        def draw_cpi(ax):
            ax.plot([x["period"] for x in pts], [x["value"] for x in pts], color=SERIES[3], linewidth=2)
            ax.set_ylabel("Index, 2010 = 100", fontsize=7, color="#6B7080")

        story += [
            Spacer(1, 4),
            Paragraph(
                f"UAE consumer price index (record, {cp.data['source']}, "
                f"{cp.data.get('licence') or ''}). General inflation, not a property price index.",
                BODY,
            ),
            _chart(draw_cpi, 2.0),
        ]

    # 10. Risk analysis
    story.append(Paragraph("10. Risk analysis", H2))
    if d.risks:
        story.append(
            _table(
                [["Level", "Risk", "Why"]]
                + [
                    [
                        Paragraph(f"<font color='{RISK[x.level].hexval()}'><b>{x.level.title()}</b></font>", CELL),
                        x.title,
                        x.detail,
                    ]
                    for x in d.risks
                ],
                [PAGE_W * 0.12, PAGE_W * 0.28, PAGE_W * 0.6],
            )
        )
    else:
        story.append(
            Paragraph(
                "No rule-based risk flags for these inputs. That does not mean the investment carries no risk.", BODY
            )
        )
    story += [Spacer(1, 6), Paragraph("Sensitivity: each row re-runs the finance engine with one input changed.", BODY)]
    story.append(
        _table(
            [["Scenario", "Net yield", "Monthly cash flow", f"Total return ({i.holding_years} years)"]]
            + [
                [s["scenario"], pct(s["net_yield_pct"]), aed(s["monthly_cash_flow_aed"]), aed(s["total_return_aed"])]
                for s in d.sensitivity
            ],
            [PAGE_W * 0.4, PAGE_W * 0.16, PAGE_W * 0.2, PAGE_W * 0.24],
            right={1, 2, 3},
        )
    )

    # AI analyst (optional)
    a = d.analysis
    if a.available:
        story.append(Paragraph("AI analyst notes", H2))
        story.append(Paragraph(f"Question: {a.data['question']}", BODY))
        for s in a.data["answer"]:
            story.append(Paragraph(s, BODY))
        story.append(
            Paragraph(
                f"Run {a.data['run_id']}. Every figure in the answer "
                f"cites tool evidence; interpretation is labelled as such.",
                SMALL,
            )
        )

    # 11-13. Sources, limitations, date
    story.append(
        KeepTogether(
            [
                Paragraph("11. Data sources", H2),
                _table(
                    [["Source", "Detail", "Licence"]]
                    + [[s["name"], s["detail"], s["licence"] or "—"] for s in d.sources],
                    [PAGE_W * 0.38, PAGE_W * 0.37, PAGE_W * 0.25],
                ),
            ]
        )
    )
    story.append(Paragraph("12. Model and data limitations", H2))
    for line in d.limitations:
        story.append(Paragraph(f"• {line}", BODY))
    story.append(Paragraph("13. Report date and disclaimer", H2))
    story.append(Paragraph(f"Generated {when}.", BODY))
    story.append(Paragraph(d.disclaimer, BODY))

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=18 * mm,
        title=f"PropIntel UAE report: {title}",
        author="PropIntel UAE",
        subject="Investment analysis (informational, not a certified valuation)",
    )
    footer = _footer(
        f"PropIntel UAE · informational, not a certified valuation or investment advice · generated {when}"
    )
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
