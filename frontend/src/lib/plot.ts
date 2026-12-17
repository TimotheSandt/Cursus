import { compile, type EvalFunction } from "mathjs";

export type Point = { x: number; y: number };

export type CompiledCurve = { label: string; evaluate: EvalFunction } | { label: string; error: string };

export function compileCurve(expr: string, label: string): CompiledCurve {
  try {
    return { label, evaluate: compile(expr) };
  } catch (e) {
    return { label, error: e instanceof Error ? e.message : String(e) };
  }
}

/**
 * Échantillonne une courbe. Les points non définis (division par zéro, log négatif…) coupent
 * la courbe : on renvoie des segments séparés.
 */
export function sampleCurve(
  evaluate: EvalFunction,
  scope: Record<string, number>,
  xMin: number,
  xMax: number,
  samples = 300,
): Point[][] {
  const segments: Point[][] = [];
  let current: Point[] = [];
  for (let i = 0; i <= samples; i++) {
    const x = xMin + ((xMax - xMin) * i) / samples;
    let y: unknown;
    try {
      y = evaluate.evaluate({ ...scope, x });
    } catch {
      y = NaN;
    }
    if (typeof y === "number" && Number.isFinite(y)) {
      current.push({ x, y });
    } else if (current.length) {
      segments.push(current);
      current = [];
    }
  }
  if (current.length) segments.push(current);
  return segments;
}

/** Bornes verticales automatiques avec 10 % de marge. */
export function autoRange(segments: Point[][]): [number, number] {
  const ys = segments.flat().map((p) => p.y);
  if (!ys.length) return [-1, 1];
  let min = Math.min(...ys);
  let max = Math.max(...ys);
  if (min === max) {
    min -= 1;
    max += 1;
  }
  const pad = (max - min) * 0.1;
  return [min - pad, max + pad];
}

/** Graduations « rondes » (1, 2, 5 × 10^n) entre min et max. */
export function niceTicks(min: number, max: number, count = 6): number[] {
  const span = max - min;
  if (span <= 0 || !Number.isFinite(span)) return [];
  const raw = span / count;
  const pow = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map((m) => m * pow).find((s) => s >= raw) ?? raw;
  const ticks: number[] = [];
  for (let t = Math.ceil(min / step) * step; t <= max + 1e-9; t += step) {
    ticks.push(Math.abs(t) < step / 1e6 ? 0 : Number(t.toPrecision(12)));
  }
  return ticks;
}
