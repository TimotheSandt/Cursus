"use client";

import type { PlotParam } from "@/lib/blocks";

export function formatNumber(v: number): string {
  if (!Number.isFinite(v)) return "—";
  return Math.abs(v) >= 1000 || (Math.abs(v) < 0.01 && v !== 0)
    ? v.toExponential(1)
    : String(Number(v.toFixed(2)));
}

export function ParamSliders({
  params,
  values,
  onChange,
}: {
  params: PlotParam[];
  values: Record<string, number>;
  onChange: (name: string, value: number) => void;
}) {
  if (!params.length) return null;
  return (
    <div className="mt-3 grid gap-3">
      {params.map((p) => (
        <label key={p.name} className="grid gap-1 text-sm">
          <span>
            {p.label} (<em>{p.name}</em>) = <strong>{formatNumber(values[p.name])}</strong>
          </span>
          <input
            type="range"
            min={p.min}
            max={p.max}
            step={p.step}
            value={values[p.name]}
            onChange={(e) => onChange(p.name, Number(e.target.value))}
            className="accent-indigo-600"
          />
        </label>
      ))}
    </div>
  );
}
