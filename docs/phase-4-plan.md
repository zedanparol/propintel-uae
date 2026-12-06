# Phase 4 plan: the AI property analyst (five agents, LangGraph)

## What will be built

`POST /api/v1/ai/chat` takes an investor's question and runs a LangGraph workflow. It returns
a structured report in which **every figure is evidence** and is labelled as one of:

- an official historical record;
- a machine-learning prediction;
- a financial calculation;
- a user or default assumption;
- AI-generated interpretation.

Each figure also carries its source, period and sample size.

| Node | What it does | Tools (real services, no LLM arithmetic) |
| --- | --- | --- |
| Understand | Pulls out the communities, property details, money amounts, criteria and the analyses asked for. Recognises unsupported questions | Rule-based parser (offline); an LLM only when a key is set |
| Research agent | Market evidence per community: sales, medians, rents, period, sample size | Market analytics over the imported DLD records |
| Valuation agent | Model estimate, comparison with comparable sales, deviation, factors, too-little-data cases | Valuation service (trained model), comparables |
| Rental agent | Comparable rent, gross and net yield, cash flow, vacancy and expense assumptions | Registered rents; the deterministic finance engine |
| Market intelligence agent | Price trend and volume change by community, CPI change over the same years, consumer inflation versus property prices | Trends; World Bank and Dubai CPI |
| Validate | Removes any sentence containing a number that is neither in the evidence nor in the question; records what was removed | Number-grounding checker |
| Resolve | Flags conflicts, for example a model estimate far from comparable sales, or small samples | Rules |
| Strategist agent | Combines the findings, checks them against the user's criteria, lists risks and limitations, writes the final structured report | Report builder |
| Store | Saves the question, plan, trace, report and cost | `data/analyses/` now; `analysis_runs` once the database is up |

**Controls:**

- shared typed state;
- structured JSON output;
- a time limit per agent;
- a retry limit for tool errors;
- a trace of every node and tool call, with timings.

**Cost.** Tokens and cost are tracked, and are zero in offline mode.

**Human confirmation.** No external action is taken: the workflow only reads data and saves
its own history. Any future action with outside effects, such as sending a report, must ask the
user first.

## Missing external requirements

- **OpenAI API key** (optional). Without it, the analyst runs in **offline mode**: the
  understanding step is rule-based and the wording uses templates filled from the evidence. With
  a key (`LLM_PROVIDER=openai`, `OPENAI_API_KEY`), an LLM writes the wording and parses the
  questions. Its output still passes the same number-grounding check, so it cannot add figures.
- **DLD data.** Until the Dubai Data files are imported, the research, valuation and rental agents
  answer "no records imported" instead of figures. The CPI evidence already works, from the World
  Bank series.

## Status (2026-12-06, night)

Built and tested; 156 tests pass in all, 8 of them AI evaluations.

- **Code:** in `backend/app/agents/`:
  - `intent.py`: understanding the question;
  - `evidence.py`: the evidence ledger and the number-grounding check;
  - `tools.py`: wrappers over the market, valuation, finance and CPI services;
  - `llm.py`: the offline and OpenAI providers, with cost tracking;
  - `graph.py`: the LangGraph workflow, with a time limit per step, retries for broken tools, a
    trace, and history stored in `data/analyses/` (git-ignored).
- **API:** `POST /api/v1/ai/chat` and `GET /api/v1/ai/analyses/{id}`.
- **AI evaluation tests** (`tests/unit/test_ai_analyst.py`):
  - unsupported questions are refused without running any tools;
  - missing data is stated, never filled;
  - the agents use the retrieved records, and every figure has a source, version and period;
  - yields equal the finance engine exactly;
  - a model that invents "37.5%" has that sentence removed and logged;
  - an estimate far from comparable sales is flagged as a conflict;
  - a slow agent times out and the run still finishes;
  - the endpoint stores its history.
- **Not yet tested against the real API:** the OpenAI provider, because no key was supplied. It
  uses structured JSON output, and its text goes through the same grounding check.
- **With real data:** once the DLD files are imported, the research, valuation and rental agents
  switch from "no records" to figures, with no code changes.
