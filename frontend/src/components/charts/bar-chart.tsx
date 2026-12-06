"use client";

/* Bars for magnitude. Horizontal (ranked categories) or vertical (a value per period, with
   negatives below a zero baseline). Bars at most 24px, 4px rounded data end, square at the
   baseline, 2px gaps, a hover tooltip per bar, a value at selected bar tips, and a table view. */

import { useId, useState } from "react";

import { AXIS_TEXT, CONTEXT, GRID, SERIES, niceTicks, tickFormatter } from "./chart-utils";
import { useWidth } from "./use-width";

export interface Bar {
  label: string;
  value: number | null;
  note?: string;
  emphasis?: boolean;
}

interface Props {
  title: string;
  bars: Bar[];
  format: (v: number) => string;
  orientation?: "horizontal" | "vertical";
  height?: number;
  caption?: string;
  colour?: string;
  labelValues?: "all" | "ends" | "none";
}

/** A bar with a 4px rounded end away from the baseline and a square end on it. */
function barPath(x: number, y: number, w: number, h: number, round: "right" | "top" | "bottom") {
  const r = Math.min(4, Math.abs(round === "right" ? w : h) / 2, (round === "right" ? h : w) / 2);
  if (round === "right")
    return `M${x},${y}h${w - r}a${r},${r} 0 0 1 ${r},${r}v${h - 2 * r}a${r},${r} 0 0 1 -${r},${r}h-${w - r}z`;
  if (round === "top")
    return `M${x},${y + h}v-${h - r}a${r},${r} 0 0 1 ${r},-${r}h${w - 2 * r}a${r},${r} 0 0 1 ${r},${r}v${h - r}z`;
  return `M${x},${y}v${h - r}a${r},${r} 0 0 0 ${r},${r}h${w - 2 * r}a${r},${r} 0 0 0 ${r},-${r}v-${h - r}z`;
}

export default function BarChart({
  title,
  bars,
  format,
  orientation = "horizontal",
  height,
  caption,
  colour = SERIES[0],
  labelValues = "all",
}: Props) {
  const [hover, setHover] = useState<number | null>(null);
  const [table, setTable] = useState(false);
  const [boxRef, width] = useWidth(640);
  const id = useId();
  const anyEmphasis = bars.some((b) => b.emphasis);
  const fill = (b: Bar) => (anyEmphasis && !b.emphasis ? CONTEXT : colour);
  const opacity = (b: Bar) => (anyEmphasis && !b.emphasis ? 0.35 : 1);
  const values = bars.map((b) => b.value ?? 0);
  const ticks = niceTicks(Math.min(0, ...values), Math.max(0, ...values));
  const tick = tickFormatter(ticks);
  const lo = ticks[0];
  const hi = ticks[ticks.length - 1];

  let svg: React.ReactNode;
  let h: number;
  if (orientation === "horizontal") {
    const labelW = Math.min(180, Math.max(90, width * 0.32));
    const band = 30;
    const thick = Math.min(24, band - 8);
    h = height ?? bars.length * band + 24;
    const innerW = Math.max(80, width - labelW - 72);
    const sx = (v: number) => labelW + ((v - lo) / (hi - lo || 1)) * innerW;
    svg = (
      <svg width={width} height={h} viewBox={`0 0 ${width} ${h}`} aria-hidden className="block max-w-full">
        {ticks.map((t) => (
          <g key={t}>
            <line x1={sx(t)} x2={sx(t)} y1={0} y2={h - 18} stroke={GRID} />
            <text x={sx(t)} y={h - 4} textAnchor="middle" fontSize={11} fill={AXIS_TEXT} className="figures">
              {tick(t)}
            </text>
          </g>
        ))}
        {bars.map((b, i) => {
          const yTop = i * band + (band - thick) / 2;
          const v = b.value;
          return (
            <g key={b.label} onPointerEnter={() => setHover(i)} onPointerLeave={() => setHover(null)}>
              <rect x={0} y={i * band} width={width} height={band} fill="transparent" />
              <text x={labelW - 10} y={yTop + thick / 2} dy="0.32em" textAnchor="end" fontSize={12} fill="#4A5060">
                {b.label.length > 26 ? `${b.label.slice(0, 25)}…` : b.label}
              </text>
              {v != null && v > 0 && (
                <path d={barPath(sx(0), yTop, Math.max(2, sx(v) - sx(0)), thick, "right")} fill={fill(b)} fillOpacity={opacity(b)} />
              )}
              {(labelValues === "all" || (labelValues === "ends" && (i === 0 || i === bars.length - 1))) && (
                <text x={v != null ? sx(Math.max(v, 0)) + 6 : sx(0) + 6} y={yTop + thick / 2} dy="0.32em" fontSize={11} fill="#4A5060" className="figures">
                  {v == null ? "too few" : format(v)}
                </text>
              )}
            </g>
          );
        })}
      </svg>
    );
  } else {
    h = height ?? 240;
    const padL = 48;
    const padB = 24;
    const innerW = Math.max(80, width - padL - 8);
    const innerH = h - padB - 12;
    const band = innerW / Math.max(1, bars.length);
    const thick = Math.min(24, Math.max(2, band - 2));
    const sy = (v: number) => 12 + innerH - ((v - lo) / (hi - lo || 1)) * innerH;
    const every = Math.max(1, Math.ceil(bars.length / Math.floor(innerW / 44)));
    svg = (
      <svg width={width} height={h} viewBox={`0 0 ${width} ${h}`} aria-hidden className="block max-w-full">
        {ticks.map((t) => (
          <g key={t}>
            <line x1={padL} x2={width - 8} y1={sy(t)} y2={sy(t)} stroke={t === 0 ? AXIS_TEXT : GRID} strokeOpacity={t === 0 ? 0.6 : 1} />
            <text x={padL - 8} y={sy(t)} dy="0.32em" textAnchor="end" fontSize={11} fill={AXIS_TEXT} className="figures">
              {tick(t)}
            </text>
          </g>
        ))}
        {bars.map((b, i) => {
          const cx = padL + i * band + band / 2;
          const v = b.value;
          return (
            <g key={b.label} onPointerEnter={() => setHover(i)} onPointerLeave={() => setHover(null)}>
              <rect x={padL + i * band} y={0} width={band} height={h} fill="transparent" />
              {v != null && v !== 0 && (
                <path
                  d={
                    v > 0
                      ? barPath(cx - thick / 2, sy(v), thick, sy(0) - sy(v), "top")
                      : barPath(cx - thick / 2, sy(0), thick, sy(v) - sy(0), "bottom")
                  }
                  fill={fill(b)}
                  fillOpacity={hover === i ? 1 : opacity(b) * 0.92}
                />
              )}
              {i % every === 0 && (
                <text x={cx} y={h - 6} textAnchor="middle" fontSize={11} fill={AXIS_TEXT} className="figures">
                  {b.label}
                </text>
              )}
            </g>
          );
        })}
      </svg>
    );
  }

  return (
    <figure className="m-0">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <figcaption id={`${id}-t`} className="text-[14px] font-[600] text-ink">
          {title}
        </figcaption>
        <button type="button" onClick={() => setTable((t) => !t)} className="text-[12px] text-accent hover:underline">
          {table ? "View as chart" : "View as table"}
        </button>
      </div>
      {table ? (
        <div className="max-h-[320px] overflow-auto rounded-xl border border-line">
          <table className="figures w-full text-[13px]">
            <tbody>
              {bars.map((b) => (
                <tr key={b.label} className="border-t border-line first:border-0">
                  <td className="px-3 py-1.5">{b.label}</td>
                  <td className="px-3 py-1.5 text-right">{b.value == null ? "too few records" : format(b.value)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div
          ref={boxRef}
          className="relative w-full"
          role="img"
          aria-labelledby={`${id}-t`}
        >
          {svg}
          {hover != null && bars[hover] && (
            <div className="pointer-events-none absolute right-2 top-0 z-10 rounded-xl border border-line bg-surface px-3 py-2 text-[12px] shadow-[var(--shadow-1)]">
              <p className="font-[600] text-ink">{bars[hover].label}</p>
              <p className="figures text-ink-2">{bars[hover].value == null ? "Too few records" : format(bars[hover].value!)}</p>
              {bars[hover].note && <p className="mt-0.5 text-ink-3">{bars[hover].note}</p>}
            </div>
          )}
        </div>
      )}
      {caption && <p className="mt-2 text-[12px] leading-[1.5] text-ink-3">{caption}</p>}
    </figure>
  );
}
