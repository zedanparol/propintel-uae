"""Deterministic investment calculations. No LLM and no randomness: the same
inputs always give the same outputs, and the front-end calculator implements the
same formulas (parity is tested against shared fixtures in shared/fixtures/).

Definitions (also documented in docs/methodology.md):
- Gross rental yield   = annual contracted rent / purchase price x 100
- Net rental yield     = (rent collected after vacancy - annual operating expenses)
                         / total acquisition cost x 100
- Operating expenses   = service charges + maintenance + management fee
                         (a share of rent collected) + other expenses
- Net operating income = rent collected - operating expenses
- Cash flow            = net operating income - debt service
- Break-even occupancy = (fixed expenses + debt service) / (rent x (1 - management rate))
- Cash-on-cash return  = year-1 cash flow / equity invested x 100 (financed cases only)

Capital appreciation defaults to 0%: growth is never assumed unless the user sets it.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

MONTHS = 12


@dataclass(frozen=True)
class FinancingInputs:
    loan_amount_aed: float
    interest_rate_annual: float  # 0.045 = 4.5%
    term_years: int
    loan_fees_aed: float = 0.0  # arrangement fees, mortgage registration


@dataclass(frozen=True)
class InvestmentInputs:
    purchase_price_aed: float
    annual_rent_aed: float
    vacancy_rate: float = 0.0  # share of the year without rent, 0..1
    service_charges_aed: float = 0.0  # per year
    maintenance_aed: float = 0.0  # per year
    management_fee_rate: float = 0.0  # share of rent collected, 0..1
    other_expenses_aed: float = 0.0  # per year (insurance, licences, ...)
    acquisition_costs_aed: float = 0.0  # transfer fee, agency fee, registration
    financing: FinancingInputs | None = None
    holding_years: int = 5
    rent_growth_rate: float = 0.0
    expense_growth_rate: float = 0.0
    appreciation_rate: float = 0.0
    selling_cost_rate: float = 0.0  # share of the exit value


class InputError(ValueError):
    """Raised with a plain-language message when inputs cannot be calculated."""


def validate_inputs(i: InvestmentInputs) -> None:
    problems: list[str] = []
    if not i.purchase_price_aed > 0:
        problems.append("Purchase price must be greater than zero.")
    for name in (
        "annual_rent_aed",
        "service_charges_aed",
        "maintenance_aed",
        "other_expenses_aed",
        "acquisition_costs_aed",
    ):
        if getattr(i, name) < 0:
            problems.append(f"{name.replace('_aed', '').replace('_', ' ').capitalize()} cannot be negative.")
    for name in ("vacancy_rate", "management_fee_rate", "selling_cost_rate"):
        v = getattr(i, name)
        if not 0 <= v < 1:
            problems.append(f"{name.replace('_', ' ').capitalize()} must be between 0% and 99.9%.")
    for name in ("rent_growth_rate", "expense_growth_rate", "appreciation_rate"):
        v = getattr(i, name)
        if not -0.5 <= v <= 0.5:
            problems.append(f"{name.replace('_', ' ').capitalize()} must be between -50% and 50% a year.")
    if not 1 <= i.holding_years <= 30:
        problems.append("Holding period must be between 1 and 30 years.")
    f = i.financing
    if f is not None:
        if f.loan_amount_aed < 0:
            problems.append("Loan amount cannot be negative.")
        if f.loan_amount_aed > i.purchase_price_aed:
            problems.append("Loan amount cannot exceed the purchase price.")
        if not 0 <= f.interest_rate_annual <= 0.3:
            problems.append("Interest rate must be between 0% and 30%.")
        if not 1 <= f.term_years <= 35:
            problems.append("Loan term must be between 1 and 35 years.")
        if f.loan_fees_aed < 0:
            problems.append("Loan fees cannot be negative.")
    if problems:
        raise InputError(" ".join(problems))


def monthly_payment(loan: float, annual_rate: float, term_years: int) -> float:
    n = term_years * MONTHS
    if loan <= 0:
        return 0.0
    r = annual_rate / MONTHS
    if r == 0:
        return loan / n
    return loan * r / (1 - (1 + r) ** (-n))


def loan_balance(loan: float, annual_rate: float, term_years: int, months_paid: int) -> float:
    if loan <= 0:
        return 0.0
    n = term_years * MONTHS
    k = min(months_paid, n)
    r = annual_rate / MONTHS
    pmt = monthly_payment(loan, annual_rate, term_years)
    if r == 0:
        return max(0.0, loan - pmt * k)
    growth = (1 + r) ** k
    return max(0.0, loan * growth - pmt * (growth - 1) / r)


@dataclass(frozen=True)
class YearProjection:
    year: int
    gross_rent_aed: float
    rent_collected_aed: float
    operating_expenses_aed: float
    net_operating_income_aed: float
    debt_service_aed: float
    cash_flow_aed: float
    cumulative_cash_flow_aed: float
    property_value_aed: float
    loan_balance_aed: float


@dataclass(frozen=True)
class InvestmentResult:
    total_acquisition_cost_aed: float
    equity_invested_aed: float
    gross_yield_pct: float
    net_yield_pct: float
    rent_collected_aed: float
    operating_expenses_aed: float
    net_operating_income_aed: float
    annual_debt_service_aed: float
    annual_cash_flow_aed: float
    monthly_cash_flow_aed: float
    break_even_occupancy_pct: float | None
    cash_on_cash_return_pct: float | None
    projected_gross_rent_aed: float
    projected_rent_collected_aed: float
    cumulative_cash_flow_aed: float
    exit_value_aed: float
    net_sale_proceeds_aed: float
    total_return_aed: float
    total_return_pct: float
    projection: list[YearProjection] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def analyse(i: InvestmentInputs) -> InvestmentResult:
    validate_inputs(i)
    f = i.financing
    loan = f.loan_amount_aed if f else 0.0
    loan_fees = f.loan_fees_aed if f else 0.0

    total_acquisition = i.purchase_price_aed + i.acquisition_costs_aed + loan_fees
    equity = total_acquisition - loan
    annual_ds = monthly_payment(loan, f.interest_rate_annual, f.term_years) * MONTHS if f else 0.0

    def expenses(rent_collected: float, growth: float) -> float:
        fixed = (i.service_charges_aed + i.maintenance_aed + i.other_expenses_aed) * growth
        return fixed + i.management_fee_rate * rent_collected

    rows: list[YearProjection] = []
    cumulative = 0.0
    for year in range(1, i.holding_years + 1):
        rent = i.annual_rent_aed * (1 + i.rent_growth_rate) ** (year - 1)
        collected = rent * (1 - i.vacancy_rate)
        opex = expenses(collected, (1 + i.expense_growth_rate) ** (year - 1))
        noi = collected - opex
        ds = annual_ds if f and year <= f.term_years else 0.0
        cf = noi - ds
        cumulative += cf
        rows.append(
            YearProjection(
                year=year,
                gross_rent_aed=rent,
                rent_collected_aed=collected,
                operating_expenses_aed=opex,
                net_operating_income_aed=noi,
                debt_service_aed=ds,
                cash_flow_aed=cf,
                cumulative_cash_flow_aed=cumulative,
                property_value_aed=i.purchase_price_aed * (1 + i.appreciation_rate) ** year,
                loan_balance_aed=loan_balance(loan, f.interest_rate_annual, f.term_years, year * MONTHS) if f else 0.0,
            )
        )

    y1 = rows[0]
    fixed_y1 = i.service_charges_aed + i.maintenance_aed + i.other_expenses_aed
    denominator = i.annual_rent_aed * (1 - i.management_fee_rate)
    break_even = ((fixed_y1 + annual_ds) / denominator * 100) if denominator > 0 else None

    last = rows[-1]
    exit_value = last.property_value_aed
    net_sale = exit_value * (1 - i.selling_cost_rate) - last.loan_balance_aed
    total_return = cumulative + net_sale - equity

    return InvestmentResult(
        total_acquisition_cost_aed=total_acquisition,
        equity_invested_aed=equity,
        gross_yield_pct=i.annual_rent_aed / i.purchase_price_aed * 100,
        net_yield_pct=(y1.rent_collected_aed - y1.operating_expenses_aed) / total_acquisition * 100,
        rent_collected_aed=y1.rent_collected_aed,
        operating_expenses_aed=y1.operating_expenses_aed,
        net_operating_income_aed=y1.net_operating_income_aed,
        annual_debt_service_aed=annual_ds,
        annual_cash_flow_aed=y1.cash_flow_aed,
        monthly_cash_flow_aed=y1.cash_flow_aed / MONTHS,
        break_even_occupancy_pct=break_even,
        cash_on_cash_return_pct=(y1.cash_flow_aed / equity * 100) if f and equity > 0 else None,
        projected_gross_rent_aed=sum(r.gross_rent_aed for r in rows),
        projected_rent_collected_aed=sum(r.rent_collected_aed for r in rows),
        cumulative_cash_flow_aed=cumulative,
        exit_value_aed=exit_value,
        net_sale_proceeds_aed=net_sale,
        total_return_aed=total_return,
        total_return_pct=total_return / equity * 100 if equity > 0 else 0.0,
        projection=rows,
    )
