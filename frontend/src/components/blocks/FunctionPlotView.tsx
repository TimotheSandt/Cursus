"use client";

import { useId, useMemo, useState } from "react";
import type { FunctionPlotBlock } from "@/lib/blocks";
import { autoRange, compileCurve, niceTicks, sampleCurve } from "@/lib/plot";

const W = 560;
const H = 320;
const M = { left: 44, right: 12, top: 12, bottom: 28 };
const COLORS = ["#4f46e5", "#e11d48", "#059669", "#d97706"];

function fmt(v: number): string {
  return Math.abs(v) >= 1000 || (Math.abs(v) < 0.01 && v !== 0)
    ? v.toExponential(1)
    : String(Number(v.toFixed(2)));
}

export function FunctionPlotView({ block }: { block: FunctionPlotBlock }) {
  const [values, setValues] = useState<Record<string, number>>(() =>
    Object.fromEntries(block.params.map((p) => [p.name, p.default])),
  );
  const clipId = `plot-${useId().replace(/[^a-zA-Z0-9]/g, "")}`;
  const curves = useMemo(() => block.curves.map((c) => compileCurve(c.expr, c.label)), [block.curves]);

  const sampled = curves.map((c) =>
    "evaluate" in c ? sampleCurve(c.evaluate, values, block.x_min, block.x_max) : [],
  );
  const [autoMin, autoMax] = autoRange(sampled.flat().length ? sampled.flat() : []);
  const yMin = block.y_min ?? autoMin;
  const yMax = block.y_max ?? autoMax;
  const errors = curves.filter((c) => "error" in c);

  const sx = (x: number) =>
    M.left + ((x - block.x_min) / (block.x_max - block.x_min)) * (W - M.left - M.right);
  const sy = (y: number) => M.top + (1 - (y - yMin) / (yMax - yMin)) * (H - M.top - M.bottom);
  const clampY = (y: number) => Math.max(yMin - (yMax - yMin), Math.min(yMax + (yMax - yMin), y));

  return (
    <figure className="rounded-xl border border-zinc-200 p-4 dark:border-zinc-800">
      <figcaption className="mb-2 font-semibold">{block.title}</figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={block.title}>
        <defs>
          <clipPath id={clipId}>
            <rect x={M.left} y={M.top} width={W - M.left - M.right} height={H - M.top - M.bottom} />
          </clipPath>
        </defs>
        {niceTicks(block.x_min, block.x_max).map((t) => (
          <g key={`x${t}`}>
            <line
              x1={sx(t)}
              x2={sx(t)}
              y1={M.top}
              y2={H - M.bottom}
              className="stroke-zinc-200 dark:stroke-zinc-800"
            />
            <text x={sx(t)} y={H - 8} textAnchor="middle" className="fill-zinc-500 text-[11px]">
              {fmt(t)}
            </text>
          </g>
        ))}
        {niceTicks(yMin, yMax).map((t) => (
          <g key={`y${t}`}>
            <line
              x1={M.left}
              x2={W - M.right}
              y1={sy(t)}
              y2={sy(t)}
              className="stroke-zinc-200 dark:stroke-zinc-800"
            />
            <text x={M.left - 6} y={sy(t) + 4} textAnchor="end" className="fill-zinc-500 text-[11px]">
              {fmt(t)}
            </text>
          </g>
        ))}
        {yMin < 0 && yMax > 0 && (
          <line x1={M.left} x2={W - M.right} y1={sy(0)} y2={sy(0)} className="stroke-zinc-400" />
        )}
        {block.x_min < 0 && block.x_max > 0 && (
          <line x1={sx(0)} x2={sx(0)} y1={M.top} y2={H - M.bottom} className="stroke-zinc-400" />
        )}
        <g clipPath={`url(#${clipId})`}>
          {sampled.map((segments, ci) =>
            segments.map((seg, si) => (
              <polyline
                key={`${ci}-${si}`}
                fill="none"
                stroke={COLORS[ci % COLORS.length]}
                strokeWidth={2.5}
                points={seg.map((p) => `${sx(p.x)},${sy(clampY(p.y))}`).join(" ")}
              />
            )),
          )}
        </g>
      </svg>
      {block.curves.length > 1 && (
        <ul className="mt-1 flex flex-wrap gap-4 text-sm">
          {block.curves.map((c, i) => (
            <li key={i} className="flex items-center gap-1">
              <span
                className="inline-block h-1 w-4 rounded"
                style={{ background: COLORS[i % COLORS.length] }}
              />
              {c.label}
            </li>
          ))}
        </ul>
      )}
      {errors.length > 0 && (
        <p className="text-sm text-amber-600">
          Expression illisible : {errors.map((e) => e.label).join(", ")}
        </p>
      )}
      <div className="mt-3 grid gap-3">
        {block.params.map((p) => (
          <label key={p.name} className="grid gap-1 text-sm">
            <span>
              {p.label} (<em>{p.name}</em>) = <strong>{fmt(values[p.name])}</strong>
            </span>
            <input
              type="range"
              min={p.min}
              max={p.max}
              step={p.step}
              value={values[p.name]}
              onChange={(e) => setValues((v) => ({ ...v, [p.name]: Number(e.target.value) }))}
              className="accent-indigo-600"
            />
          </label>
        ))}
      </div>
      <p className="mt-3 text-sm text-zinc-600 dark:text-zinc-400">👉 {block.caption}</p>
    </figure>
  );
}
