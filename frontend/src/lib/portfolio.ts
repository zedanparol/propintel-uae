/* Portfolio Simulator and Data Sources: API clients and types. Every figure the simulator shows
   comes from POST /investment/portfolio (the backend finance engine); this file only shapes
   requests. */

import { API } from "@/lib/api";

export type Num = number | "";

export interface PropertyForm {
  id: string;
  name: string;
  price: Num;
  rent: Num;
  vacancy: Num; // %
  service: Num;
  maintenance: Num;
  management: Num; // %
  acquisition: Num;
  growth: Num; // % a year
  loan: Num;
  rate: Num; // %
  term: Num;
}

export interface ScenarioForm {
  rent: number; // % change
  vacancy: number; // points
  expenses: number; // % change
  growthOn: boolean;
  growth: number; // % a year, replaces each property's own
  rate: number; // points
}

export const NEUTRAL: ScenarioForm = { rent: 0, vacancy: 0, expenses: 0, growthOn: false, growth: 0, rate: 0 };

export const PRESETS: { label: string; scenario: ScenarioForm }[] = [
  { label: "Rents fall 10%", scenario: { ...NEUTRAL, rent: -10 } },
  { label: "Vacancy +10 points", scenario: { ...NEUTRAL, vacancy: 10 } },
  { label: "Rates +1.5 points", scenario: { ...NEUTRAL, rate: 1.5 } },
  { label: "Costs +20%", scenario: { ...NEUTRAL, expenses: 20 } },
  { label: "Stress test", scenario: { rent: -15, vacancy: 10, expenses: 20, growthOn: true, growth: -3, rate: 1.5 } },
];

export interface Totals {
  properties: number;
  purchase_price_aed: number;
  total_acquisition_cost_aed: number;
  equity_invested_aed: number;
  gross_rent_aed: number;
  rent_collected_aed: number;
  operating_expenses_aed: number;
  net_operating_income_aed: number;
  annual_debt_service_aed: number;
  annual_cash_flow_aed: number;
  monthly_cash_flow_aed: number;
  gross_yield_pct: number;
  net_yield_pct: number;
  cash_on_cash_return_pct: number | null;
  cumulative_cash_flow_aed: number;
  exit_value_aed: number;
  net_sale_proceeds_aed: number;
  total_return_aed: number;
  total_return_pct: number | null;
  properties_with_negative_cash_flow: number;
}

export interface Year {
  year: number;
  cash_flow_aed: number;
  cumulative_cash_flow_aed: number;
  property_value_aed: number;
  loan_balance_aed: number;
}

export type PropertyFigures = Record<
  | "total_acquisition_cost_aed"
  | "equity_invested_aed"
  | "gross_yield_pct"
  | "net_yield_pct"
  | "annual_cash_flow_aed"
  | "monthly_cash_flow_aed"
  | "break_even_occupancy_pct"
  | "cumulative_cash_flow_aed"
  | "exit_value_aed"
  | "total_return_aed",
  number | null
>;

export interface Simulation {
  base: { totals: Totals; years: Year[] };
  scenario: { totals: Totals; years: Year[] };
  scenario_is_neutral: boolean;
  properties: { name: string; rent_kind: string; price_kind: string; base: PropertyFigures; scenario: PropertyFigures; scenario_notes: string[] }[];
  formulas: Record<string, string>;
  warnings: string[];
  disclaimer: string;
  engine: string;
}

export type SimOutcome = ({ status: "ok" } & Simulation) | { status: "invalid" | "unreachable"; message: string };

const n = (v: Num, fallback = 0) => (v === "" ? fallback : v);
const iv = (value: number) => ({ value });

export async function simulate(properties: PropertyForm[], s: ScenarioForm, years: number): Promise<SimOutcome> {
  const body = {
    holding_years: years,
    scenario: {
      rent_change: s.rent / 100,
      vacancy_change_points: s.vacancy / 100,
      expense_change: s.expenses / 100,
      appreciation_rate: s.growthOn ? s.growth / 100 : null,
      interest_rate_change_points: s.rate / 100,
    },
    properties: properties.map((p, i) => ({
      name: p.name.trim() || `Property ${i + 1}`,
      investment: {
        purchase_price_aed: iv(n(p.price)),
        annual_rent_aed: iv(n(p.rent)),
        vacancy_rate: iv(n(p.vacancy) / 100),
        service_charges_aed: iv(n(p.service)),
        maintenance_aed: iv(n(p.maintenance)),
        management_fee_rate: iv(n(p.management) / 100),
        acquisition_costs_aed: iv(n(p.acquisition)),
        appreciation_rate: iv(n(p.growth) / 100),
        holding_years: years,
        financing:
          n(p.loan) > 0
            ? { loan_amount_aed: n(p.loan), interest_rate_annual: n(p.rate) / 100, term_years: n(p.term, 25) }
            : null,
      },
    })),
  };
  try {
    const res = await fetch(`${API}/api/v1/investment/portfolio`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
    });
    const j = await res.json().catch(() => null);
    if (!res.ok) {
      const d = j?.error?.details?.issues?.[0];
      if (d?.msg) {
        const where = (d.loc as (string | number)[]).filter((x) => x !== "body" && x !== "investment" && x !== "value");
        const field = where.map((x) => (typeof x === "number" ? `property ${x + 1}` : x.replaceAll("_", " "))).join(", ");
        return { status: "invalid", message: `${field}: ${d.msg}` };
      }
      return { status: "invalid", message: j?.error?.message ?? `HTTP ${res.status}` };
    }
    return { status: "ok", ...(j as Simulation) };
  } catch {
    return { status: "unreachable", message: "The PropIntel API is not reachable." };
  }
}

/* ---- Data Sources ---- */

export interface RawFile {
  dataset: string | null;
  file: string | null;
  retrieved_at: string | null;
  retrieval_method: string | null;
  size_bytes: number | null;
  sha256: string | null;
  licence: string | null;
}

export interface ImportRun {
  dataset: string | null;
  version: string | null;
  status: string | null;
  finished_at: string | null;
  raw_rows: number | null;
  stored_rows: number | null;
  period_start: string | null;
  period_end: string | null;
  is_demo: boolean;
  issues: number;
}

export interface Source {
  key: string;
  name: string;
  publisher: string;
  category: string;
  emirate_code: string | null;
  homepage_url: string;
  access_method: string;
  access_label: string;
  access_detail: string;
  licence_name: string | null;
  licence_url: string | null;
  attribution: string;
  status: "available" | "partial" | "unavailable" | "not_checked";
  status_detail: string;
  local: { state: "imported" | "downloaded" | "not_imported"; raw_files: RawFile[]; imports: ImportRun[] };
}

export interface Catalogue {
  sources: Source[];
  summary: { registered: number; imported: number; downloaded_only: number; not_imported: number };
  note: string;
}

export async function getSources(): Promise<({ status: "ok" } & Catalogue) | { status: "unreachable"; message: string }> {
  try {
    const res = await fetch(`${API}/api/v1/data/sources`);
    if (!res.ok) return { status: "unreachable", message: `The API answered HTTP ${res.status}.` };
    return { status: "ok", ...((await res.json()) as Catalogue) };
  } catch {
    return { status: "unreachable", message: "The PropIntel API is not reachable." };
  }
}
