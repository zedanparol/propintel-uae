"""Portfolio Simulator: run several properties through the finance engine twice, once on your
assumptions (base) and once with a scenario applied to all of them, and add the results up.

Deterministic arithmetic only. The scenario changes inputs; every output comes from
`finance.analyse`. Capital growth is whatever you set (0% by default): never assumed."""

from __future__ import annotations

from dataclasses import dataclass, replace

from app.services.finance import FinancingInputs, InputError, InvestmentInputs, InvestmentResult, analyse

MAX_PROPERTIES = 10
MAX_VACANCY = 0.95


@dataclass(frozen=True)
class Scenario:
    rent_change: float = 0.0  # -0.10 = rents 10% lower
    vacancy_change_points: float = 0.0  # 0.05 = vacancy 5 points higher
    expense_change: float = 0.0  # applies to service charges, maintenance and other expenses
    appreciation_rate: float | None = None  # None keeps each property's own assumption
    interest_rate_change_points: float = 0.0  # 0.01 = loans 1 point dearer

    def is_neutral(self) -> bool:
        return (
            self.rent_change == 0
            and self.vacancy_change_points == 0
            and self.expense_change == 0
            and self.appreciation_rate is None
            and self.interest_rate_change_points == 0
        )


def validate_scenario(s: Scenario) -> None:
    problems: list[str] = []
    if not -0.9 <= s.rent_change <= 1:
        problems.append("Rent change must be between -90% and +100%.")
    if not -0.95 <= s.vacancy_change_points <= 0.95:
        problems.append("Vacancy change must be between -95 and +95 points.")
    if not -0.9 <= s.expense_change <= 2:
        problems.append("Expense change must be between -90% and +200%.")
    if s.appreciation_rate is not None and not -0.5 <= s.appreciation_rate <= 0.5:
        problems.append("Capital growth must be between -50% and 50% a year.")
    if not -0.3 <= s.interest_rate_change_points <= 0.3:
        problems.append("Interest rate change must be between -30 and +30 points.")
    if problems:
        raise InputError(" ".join(problems))


def apply_scenario(i: InvestmentInputs, s: Scenario) -> tuple[InvestmentInputs, list[str]]:
    """The inputs with the scenario applied, and notes on any value that had to be limited."""
    notes: list[str] = []
    vacancy = i.vacancy_rate + s.vacancy_change_points
    if vacancy < 0 or vacancy > MAX_VACANCY:
        notes.append(f"vacancy limited to {'0' if vacancy < 0 else '95'}%")
        vacancy = min(max(vacancy, 0.0), MAX_VACANCY)
    fin = i.financing
    if fin is not None and s.interest_rate_change_points:
        rate = fin.interest_rate_annual + s.interest_rate_change_points
        if rate < 0 or rate > 0.3:
            notes.append(f"interest rate limited to {'0' if rate < 0 else '30'}%")
            rate = min(max(rate, 0.0), 0.3)
        fin = replace(fin, interest_rate_annual=rate)
    k = 1 + s.expense_change
    out = replace(
        i,
        annual_rent_aed=i.annual_rent_aed * (1 + s.rent_change),
        vacancy_rate=vacancy,
        service_charges_aed=i.service_charges_aed * k,
        maintenance_aed=i.maintenance_aed * k,
        other_expenses_aed=i.other_expenses_aed * k,
        appreciation_rate=i.appreciation_rate if s.appreciation_rate is None else s.appreciation_rate,
        financing=fin,
    )
    return out, notes


@dataclass
class PortfolioTotals:
    properties: int
    purchase_price_aed: float
    total_acquisition_cost_aed: float
    equity_invested_aed: float
    gross_rent_aed: float
    rent_collected_aed: float
    operating_expenses_aed: float
    net_operating_income_aed: float
    annual_debt_service_aed: float
    annual_cash_flow_aed: float
    monthly_cash_flow_aed: float
    gross_yield_pct: float
    net_yield_pct: float
    cash_on_cash_return_pct: float | None
    cumulative_cash_flow_aed: float
    exit_value_aed: float
    net_sale_proceeds_aed: float
    total_return_aed: float
    total_return_pct: float | None
    properties_with_negative_cash_flow: int


@dataclass
class PortfolioYear:
    year: int
    cash_flow_aed: float
    cumulative_cash_flow_aed: float
    property_value_aed: float
    loan_balance_aed: float


@dataclass
class PortfolioRun:
    totals: PortfolioTotals
    years: list[PortfolioYear]
    results: list[InvestmentResult]


def _total(inputs: list[InvestmentInputs], results: list[InvestmentResult]) -> PortfolioRun:
    price = sum(i.purchase_price_aed for i in inputs)
    gross_rent = sum(i.annual_rent_aed for i in inputs)
    acq = sum(r.total_acquisition_cost_aed for r in results)
    equity = sum(r.equity_invested_aed for r in results)
    noi = sum(r.net_operating_income_aed for r in results)
    cash = sum(r.annual_cash_flow_aed for r in results)
    total_return = sum(r.total_return_aed for r in results)
    totals = PortfolioTotals(
        properties=len(results),
        purchase_price_aed=price,
        total_acquisition_cost_aed=acq,
        equity_invested_aed=equity,
        gross_rent_aed=gross_rent,
        rent_collected_aed=sum(r.rent_collected_aed for r in results),
        operating_expenses_aed=sum(r.operating_expenses_aed for r in results),
        net_operating_income_aed=noi,
        annual_debt_service_aed=sum(r.annual_debt_service_aed for r in results),
        annual_cash_flow_aed=cash,
        monthly_cash_flow_aed=cash / 12,
        gross_yield_pct=gross_rent / price * 100,
        net_yield_pct=noi / acq * 100,
        cash_on_cash_return_pct=cash / equity * 100 if equity > 0 else None,
        cumulative_cash_flow_aed=sum(r.cumulative_cash_flow_aed for r in results),
        exit_value_aed=sum(r.exit_value_aed for r in results),
        net_sale_proceeds_aed=sum(r.net_sale_proceeds_aed for r in results),
        total_return_aed=total_return,
        total_return_pct=total_return / equity * 100 if equity > 0 else None,
        properties_with_negative_cash_flow=sum(1 for r in results if r.annual_cash_flow_aed < 0),
    )
    horizon = max(len(r.projection) for r in results)
    years: list[PortfolioYear] = []
    for n in range(horizon):
        rows = [r.projection[n] for r in results if n < len(r.projection)]
        years.append(
            PortfolioYear(
                year=n + 1,
                cash_flow_aed=sum(x.cash_flow_aed for x in rows),
                cumulative_cash_flow_aed=sum(x.cumulative_cash_flow_aed for x in rows),
                property_value_aed=sum(x.property_value_aed for x in rows),
                loan_balance_aed=sum(x.loan_balance_aed for x in rows),
            )
        )
    return PortfolioRun(totals=totals, years=years, results=results)


def simulate(
    properties: list[InvestmentInputs], scenario: Scenario, holding_years: int
) -> tuple[PortfolioRun, PortfolioRun, list[list[str]]]:
    """Base and scenario runs over one shared holding period, plus per-property scenario notes."""
    if not 1 <= len(properties) <= MAX_PROPERTIES:
        raise InputError(f"Add between 1 and {MAX_PROPERTIES} properties.")
    if not 1 <= holding_years <= 30:
        raise InputError("Holding period must be between 1 and 30 years.")
    validate_scenario(scenario)
    base_inputs = [replace(p, holding_years=holding_years) for p in properties]
    base_results: list[InvestmentResult] = []
    for n, p in enumerate(base_inputs, start=1):
        try:
            base_results.append(analyse(p))
        except InputError as exc:
            raise InputError(f"Property {n}: {exc}") from exc
    applied = [apply_scenario(p, scenario) for p in base_inputs]
    scen_inputs = [a[0] for a in applied]
    scen_results = [analyse(p) for p in scen_inputs]
    return _total(base_inputs, base_results), _total(scen_inputs, scen_results), [a[1] for a in applied]


__all__ = [
    "MAX_PROPERTIES",
    "FinancingInputs",
    "PortfolioRun",
    "PortfolioTotals",
    "PortfolioYear",
    "Scenario",
    "apply_scenario",
    "simulate",
    "validate_scenario",
]
