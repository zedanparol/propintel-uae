/* Shared chart pieces. Palette and mark rules: docs/design-plan.md section 3 (validated with the
   dataviz validator): categorical hues in fixed order, 2px lines, bars at most 24px with 4px
   rounded data ends, hairline solid grid, one y-axis, text never in the series colour. */

export const SERIES = ["#3364A3", "#0E9A94", "#B87522", "#8B4486", "#76923B"]; // Gulf blue, Sea teal, Copper, Plum, Olive
export const GRID = "#E8E4DD";
export const AXIS_TEXT = "#6B7080"; // --ink-3
export const CONTEXT = "#6B7080";

/** Round tick values covering [min, max], about `count` of them. */
export function niceTicks(min: number, max: number, count = 5): number[] {
  if (!Number.isFinite(min) || !Number.isFinite(max)) return [0];
  if (min === max) {
    const pad = Math.abs(min) * 0.1 || 1;
    min -= pad;
    max += pad;
  }
  const span = max - min;
  const raw = span / Math.max(1, count - 1);
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => span / s <= count) ?? 10 * mag;
  const start = Math.floor(min / step) * step;
  const ticks: number[] = [];
  // Ticks must enclose the data: keep going until the last tick is at or above the maximum.
  for (let v = start; ticks.length < 2 || ticks[ticks.length - 1] < max; v += step) ticks.push(Math.round(v / step) * step);
  return ticks;
}

const compact = new Intl.NumberFormat("en-AE", { notation: "compact", maximumFractionDigits: 1 });
const full = new Intl.NumberFormat("en-AE", { maximumFractionDigits: 2 });

/** Axis ticks: in full under 10,000, compact above (one style per axis). */
export function tickFormatter(ticks: number[]): (v: number) => string {
  const big = ticks.some((t) => Math.abs(t) >= 10_000);
  return (v) => (big ? compact.format(v) : full.format(v));
}
