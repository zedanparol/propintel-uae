"use client";

/* Line chart for change over time. One y-axis. Crosshair and tooltip on hover or keyboard
   (arrow keys move along the x-axis). A legend for two or more series, an end label per series
   (four or fewer), gaps where a value is missing, and a table view. */

import { useId, useMemo, useState } from "react";

import { AXIS_TEXT, GRID, SERIES, niceTicks, tickFormatter } from "./chart-utils";
import { useWidth } from "./use-width";

export interface LineSeries {
  key: string;
  label: string;
  color?: string;
  points: { x: string; y: number | null }[];
}

interface Props {
  title: string;
  series: LineSeries[];
  format: (v: number) => string;
  height?: number;
  baseline?: number; // a reference line, e.g. 100 for an index
  baselineLabel?: string;
  zeroBased?: boolean;
  caption?: string;
}

const PAD = { top: 16, right: 112, bottom: 28, left: 52 };

export default function LineChart({ title, series, format, height = 280, baseline, baselineLabel, zeroBased, caption }: Props) {
  const [hover, setHover] = useState<number | null>(null);
  const [table, setTable] = useState(false);
  const [boxRef, width] = useWidth(720);
  const id = useId();

  const xs = useMemo(() => {
    const all = new Set<string>();
    for (const s of series) for (const p of s.points) all.add(p.x);
    return [...all].sort();
  }, [series]);
  const values = series.flatMap((s) => s.points.map((p) => p.y).filter((v): v is number => v != null));
  if (baseline != null) values.push(baseline);
  const ticks = niceTicks(zeroBased ? Math.min(0, ...values) : Math.min(...values), Math.max(...values));
  const yMin = ticks[0];
  const yMax = ticks[ticks.length - 1];
  const tick = tickFormatter(ticks);
  const innerW = Math.max(120, width - PAD.left - PAD.right);
  const innerH = height - PAD.top - PAD.bottom;
  const x = (i: number) => PAD.left + (xs.length <= 1 ? innerW / 2 : (i / (xs.length - 1)) * innerW);
  const y = (v: number) => PAD.top + innerH - ((v - yMin) / (yMax - yMin || 1)) * innerH;
  const colour = (i: number, s: LineSeries) => s.color ?? SERIES[i % SERIES.length];
  const labelEvery = Math.max(1, Math.ceil(xs.length / Math.max(2, Math.floor(innerW / 64))));

  const paths = series.map((s) => {
    const byX = new Map(s.points.map((p) => [p.x, p.y]));
    let d = "";
    let pen = false;
    xs.forEach((xv, i) => {
      const v = byX.get(xv);
      if (v == null) {
        pen = false;
        return;
      }
      d += `${pen ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`;
      pen = true;
    });
    const last = [...xs.keys()].reverse().find((i) => byX.get(xs[i]) != null);
    return { d, byX, last };
  });

  const onMove = (clientX: number, el: HTMLElement) => {
    const rect = el.getBoundingClientRect();
    if (!rect || !xs.length) return;
    const px = ((clientX - rect.left) / rect.width) * width;
    const i = Math.round(((px - PAD.left) / innerW) * (xs.length - 1));
    setHover(Math.max(0, Math.min(xs.length - 1, i)));
  };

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
      {series.length >= 2 && (
        <ul className="mb-2 flex flex-wrap gap-x-4 gap-y-1 text-[12px] text-ink-2" aria-label="Legend">
          {series.map((s, i) => (
            <li key={s.key} className="flex items-center gap-1.5">
              <span aria-hidden className="h-[2px] w-4 rounded" style={{ background: colour(i, s) }} />
              {s.label}
            </li>
          ))}
        </ul>
      )}
      {table ? (
        <div className="max-h-[320px] overflow-auto rounded-xl border border-line">
          <table className="figures w-full text-[13px]">
            <thead className="sticky top-0 bg-muted text-left text-[12px] text-ink-2">
              <tr>
                <th className="px-3 py-1.5 font-[560]">Period</th>
                {series.map((s) => (
                  <th key={s.key} className="px-3 py-1.5 text-right font-[560]">
                    {s.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {xs.map((xv) => (
                <tr key={xv} className="border-t border-line">
                  <td className="px-3 py-1.5">{xv}</td>
                  {paths.map((p, i) => {
                    const v = p.byX.get(xv);
                    return (
                      <td key={series[i].key} className="px-3 py-1.5 text-right">
                        {v == null ? "—" : format(v)}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div
          ref={boxRef}
          className="relative w-full touch-pan-y outline-none focus-visible:ring-2 focus-visible:ring-accent/40"
          tabIndex={0}
          role="img"
          aria-labelledby={`${id}-t`}
          aria-describedby={`${id}-d`}
          onPointerMove={(e) => onMove(e.clientX, e.currentTarget)}
          onPointerLeave={() => setHover(null)}
          onKeyDown={(e) => {
            if (e.key === "ArrowRight") setHover((h) => Math.min(xs.length - 1, (h ?? -1) + 1));
            if (e.key === "ArrowLeft") setHover((h) => Math.max(0, (h ?? xs.length) - 1));
            if (e.key === "Escape") setHover(null);
          }}
        >
          <p id={`${id}-d`} className="sr-only">
            {series.map((s, i) => {
              const p = paths[i];
              return p.last != null ? `${s.label}: ${format(p.byX.get(xs[p.last])!)} in ${xs[p.last]}. ` : "";
            })}
            Use the table view for every value.
          </p>
          <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} aria-hidden className="block max-w-full">
            {ticks.map((t) => (
              <g key={t}>
                <line x1={PAD.left} x2={PAD.left + innerW} y1={y(t)} y2={y(t)} stroke={GRID} strokeWidth={1} />
                <text x={PAD.left - 8} y={y(t)} dy="0.32em" textAnchor="end" fontSize={11} fill={AXIS_TEXT} className="figures">
                  {tick(t)}
                </text>
              </g>
            ))}
            {baseline != null && (
              <g>
                <line x1={PAD.left} x2={PAD.left + innerW} y1={y(baseline)} y2={y(baseline)} stroke={AXIS_TEXT} strokeWidth={1} strokeOpacity={0.6} />
                {baselineLabel && (
                  <text x={PAD.left + innerW + 6} y={y(baseline)} dy="0.32em" fontSize={11} fill={AXIS_TEXT}>
                    {baselineLabel}
                  </text>
                )}
              </g>
            )}
            {xs.map((xv, i) =>
              i % labelEvery === 0 || i === xs.length - 1 ? (
                <text key={xv} x={x(i)} y={height - 8} textAnchor="middle" fontSize={11} fill={AXIS_TEXT} className="figures">
                  {xv}
                </text>
              ) : null,
            )}
            {paths.map((p, i) => (
              <path key={series[i].key} d={p.d} fill="none" stroke={colour(i, series[i])} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
            ))}
            {paths.map((p, i) =>
              p.last != null ? (
                <g key={series[i].key}>
                  <circle cx={x(p.last)} cy={y(p.byX.get(xs[p.last])!)} r={4} fill={colour(i, series[i])} stroke="#fff" strokeWidth={2} />
                  {series.length <= 4 && (
                    <text x={x(p.last) + 8} y={y(p.byX.get(xs[p.last])!)} dy="0.32em" fontSize={11} fill="#4A5060" className="figures">
                      {format(p.byX.get(xs[p.last])!)}
                    </text>
                  )}
                </g>
              ) : null,
            )}
            {hover != null && (
              <g>
                <line x1={x(hover)} x2={x(hover)} y1={PAD.top} y2={PAD.top + innerH} stroke={AXIS_TEXT} strokeWidth={1} strokeOpacity={0.5} />
                {paths.map((p, i) => {
                  const v = p.byX.get(xs[hover]);
                  return v == null ? null : (
                    <circle key={series[i].key} cx={x(hover)} cy={y(v)} r={4} fill={colour(i, series[i])} stroke="#fff" strokeWidth={2} />
                  );
                })}
              </g>
            )}
          </svg>
          {hover != null && (
            <div
              className="pointer-events-none absolute top-2 z-10 min-w-[150px] rounded-xl border border-line bg-surface px-3 py-2 text-[12px] shadow-[var(--shadow-1)]"
              style={{ left: `${Math.min(((x(hover) + 12) / width) * 100, 70)}%` }}
            >
              <p className="font-[600] text-ink">{xs[hover]}</p>
              {paths.map((p, i) => {
                const v = p.byX.get(xs[hover]);
                return (
                  <p key={series[i].key} className="figures mt-0.5 flex items-center gap-1.5 text-ink-2">
                    <span aria-hidden className="h-2 w-2 rounded-full" style={{ background: colour(i, series[i]) }} />
                    {series.length >= 2 && <span>{series[i].label}:</span>}
                    <span className="font-[560] text-ink">{v == null ? "no value" : format(v)}</span>
                  </p>
                );
              })}
            </div>
          )}
        </div>
      )}
      {caption && <p className="mt-2 text-[12px] leading-[1.5] text-ink-3">{caption}</p>}
    </figure>
  );
}
