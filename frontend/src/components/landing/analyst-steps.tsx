/* The AI analyst's run order, as a table (design plan 12b: the table works on its own).
   Mirrors backend/app/agents/graph.py. */

const STEPS: [string, string, string][] = [
  ["Understand", "Reads the question: community, property type, bedrooms, budget.", "Rule-based intent parser"],
  ["Plan", "Decides which specialists run. Unsupported questions go straight to the report with the reason.", "Planner"],
  ["Research", "Collects registered sales for the community, with period and sample size.", "Community evidence tool"],
  ["Valuation", "Places a price against comparable sales and, when a trained model exists, its estimate and range.", "Comparables, valuation model"],
  ["Rental", "Finds comparable registered rents and runs the yield.", "Comparable rents, finance engine"],
  ["Market", "Describes price trends and compares them with UAE inflation.", "Trend tool, World Bank CPI"],
  ["Validate", "Removes any sentence whose numbers do not appear in the tool results or the question.", "Number-grounding validator"],
  ["Resolve", "Settles conflicts between specialists and marks what is missing.", "Resolver"],
  ["Strategist", "Writes the reading of the evidence, labelled as interpretation.", "Language model, or offline template"],
  ["Report", "Assembles figures, sources and caveats into one answer.", "Report builder"],
  ["Store", "Saves the run and its trace so it can be reopened.", "Analysis store"],
];

export default function AnalystSteps() {
  return (
    <div className="glass overflow-x-auto">
      <table className="w-full min-w-[640px] text-[14px]">
        <caption className="sr-only">AI analyst steps in run order</caption>
        <thead className="bg-muted text-left text-[12px] text-ink-2">
          <tr>
            <th scope="col" className="px-5 py-2.5 font-[560]">Step</th>
            <th scope="col" className="px-5 py-2.5 font-[560]">What it does</th>
            <th scope="col" className="px-5 py-2.5 font-[560]">Tools</th>
          </tr>
        </thead>
        <tbody>
          {STEPS.map(([name, what, tools], i) => (
            <tr key={name} className="border-t border-line align-top">
              <th scope="row" className="whitespace-nowrap px-5 py-3 text-left font-[560] text-ink">
                <span className="figures mr-2 text-ink-3">{i + 1}</span>
                {name}
              </th>
              <td className="px-5 py-3 text-ink-2">{what}</td>
              <td className="px-5 py-3 text-ink-3">{tools}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
