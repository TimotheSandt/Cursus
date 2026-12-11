"use client";

import { useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import { defaultParams, type SimulationBlock } from "@/lib/blocks";
import { evalNumber } from "@/lib/expr";
import { niceTicks } from "@/lib/plot";
import { simulate } from "@/lib/simulate";
import { formatNumber, ParamSliders } from "./ParamSliders";

const COLORS = ["#4f46e5", "#e11d48", "#059669", "#d97706"];
const W = 560;
const H = 220;
const M = { left: 44, right: 12, top: 10, bottom: 26 };

function range(values: number[]): [number, number] {
  if (!values.length) return [-1, 1];
  let min = Math.min(...values);
  let max = Math.max(...values);
  if (min === max) {
    min -= 1;
    max += 1;
  }
  const pad = (max - min) * 0.08;
  return [min - pad, max + pad];
}

export function SimulationView({ block }: { block: SimulationBlock }) {
  const [values, setValues] = useState(() => defaultParams(block.params));
  const [frame, setFrame] = useState(0); // indice du pas affiché
  const [playing, setPlaying] = useState(false);
  const raf = useRef<number | null>(null);

  // Le calcul (jusqu'à 12 000 pas) suit les curseurs en différé pour ne pas bloquer le glissement.
  const simValues = useDeferredValue(values);
  const result = useMemo(
    () => simulate(block.variables, simValues, block.duration),
    [block.variables, block.duration, simValues],
  );
  const last = Math.max(0, result.t.length - 1);
  const shown = Math.min(frame, last);

  // Lecture en temps réel : le temps simulé avance au rythme de l'horloge.
  useEffect(() => {
    if (!playing) return;
    const start = performance.now() - (result.t[shown] ?? 0) * 1000;
    const tick = (now: number) => {
      const elapsed = (now - start) / 1000;
      // Pas de temps fixe : l'indice se calcule directement.
      const dt = result.t[1] ?? 0;
      const index = dt > 0 ? Math.ceil(elapsed / dt) : last + 1;
      if (index > last) {
        setFrame(last);
        setPlaying(false);
        return;
      }
      setFrame(index);
      raf.current = requestAnimationFrame(tick);
    };
    raf.current = requestAnimationFrame(tick);
    return () => {
      if (raf.current !== null) cancelAnimationFrame(raf.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- relancer seulement sur lecture / nouvelles données
  }, [playing, result]);

  const sx = (t: number) => M.left + (t / block.duration) * (W - M.left - M.right);
  const plotted = block.plot.map((name) => result.series[name] ?? []);
  const [yMin, yMax] = range(plotted.flat());
  const sy = (y: number) => M.top + (1 - (y - yMin) / (yMax - yMin)) * (H - M.top - M.bottom);

  const trajectory = useMemo(() => {
    if (!block.trajectory) return null;
    const [ex, ey] = block.trajectory;
    const points = result.t.map((t, i) => {
      const scope = {
        ...simValues,
        t,
        ...Object.fromEntries(block.variables.map((v) => [v.name, result.series[v.name]?.[i] ?? NaN])),
      };
      return { x: evalNumber(ex, scope), y: evalNumber(ey, scope) };
    });
    const finite = points.filter((p) => Number.isFinite(p.x) && Number.isFinite(p.y));
    const [xMin, xMax] = range(finite.map((p) => p.x));
    const [tyMin, tyMax] = range(finite.map((p) => p.y));
    // Même échelle sur les deux axes pour ne pas déformer le mouvement.
    const span = Math.max(xMax - xMin, tyMax - tyMin);
    const cx = (xMin + xMax) / 2;
    const cy = (tyMin + tyMax) / 2;
    return { points, x0: cx - span / 2, y0: cy - span / 2, span };
  }, [block.trajectory, block.variables, result, simValues]);

  const S = 240;
  const tx = (x: number) => (trajectory ? ((x - trajectory.x0) / trajectory.span) * (S - 20) + 10 : 0);
  const ty = (y: number) => (trajectory ? S - 10 - ((y - trajectory.y0) / trajectory.span) * (S - 20) : 0);
  const current = trajectory?.points[shown];

  return (
    <figure className="rounded-xl border border-zinc-200 p-4 dark:border-zinc-800" data-testid="simulation">
      <figcaption className="mb-2 font-semibold">{block.title}</figcaption>

      {trajectory && current && (
        <svg
          viewBox={`0 0 ${S} ${S}`}
          className="mx-auto mb-2 w-full max-w-60"
          role="img"
          aria-label="Animation"
        >
          <rect x={0} y={0} width={S} height={S} rx={8} className="fill-zinc-50 dark:fill-zinc-900" />
          <polyline
            fill="none"
            stroke="#a5b4fc"
            strokeWidth={1.5}
            points={trajectory.points
              .slice(0, shown + 1)
              .filter((p) => Number.isFinite(p.x) && Number.isFinite(p.y))
              .map((p) => `${tx(p.x)},${ty(p.y)}`)
              .join(" ")}
          />
          <line x1={tx(0)} y1={ty(0)} x2={tx(current.x)} y2={ty(current.y)} className="stroke-zinc-300" />
          <circle cx={tx(current.x)} cy={ty(current.y)} r={8} fill="#4f46e5" />
        </svg>
      )}

      {block.plot.length > 0 && (
        <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Évolution dans le temps">
          {niceTicks(0, block.duration).map((t) => (
            <g key={`t${t}`}>
              <line
                x1={sx(t)}
                x2={sx(t)}
                y1={M.top}
                y2={H - M.bottom}
                className="stroke-zinc-200 dark:stroke-zinc-800"
              />
              <text x={sx(t)} y={H - 8} textAnchor="middle" className="fill-zinc-500 text-[11px]">
                {formatNumber(t)} s
              </text>
            </g>
          ))}
          {niceTicks(yMin, yMax, 4).map((v) => (
            <g key={`y${v}`}>
              <line
                x1={M.left}
                x2={W - M.right}
                y1={sy(v)}
                y2={sy(v)}
                className="stroke-zinc-200 dark:stroke-zinc-800"
              />
              <text x={M.left - 6} y={sy(v) + 4} textAnchor="end" className="fill-zinc-500 text-[11px]">
                {formatNumber(v)}
              </text>
            </g>
          ))}
          {plotted.map((serie, i) => (
            <polyline
              key={i}
              fill="none"
              stroke={COLORS[i % COLORS.length]}
              strokeWidth={2}
              points={serie
                .slice(0, shown + 1)
                .map((y, k) => `${sx(result.t[k])},${sy(y)}`)
                .join(" ")}
            />
          ))}
          <line
            x1={sx(result.t[shown] ?? 0)}
            x2={sx(result.t[shown] ?? 0)}
            y1={M.top}
            y2={H - M.bottom}
            className="stroke-indigo-300"
          />
        </svg>
      )}

      <ul className="mt-1 flex flex-wrap gap-4 text-sm">
        {block.plot.map((name, i) => {
          const variable = block.variables.find((v) => v.name === name);
          return (
            <li key={name} className="flex items-center gap-1">
              <span
                className="inline-block h-1 w-4 rounded"
                style={{ background: COLORS[i % COLORS.length] }}
              />
              {variable?.label ?? name} = <strong>{formatNumber(result.series[name]?.[shown] ?? NaN)}</strong>
            </li>
          );
        })}
      </ul>

      <div className="mt-3 flex items-center gap-3">
        <button
          type="button"
          onClick={() => {
            if (!playing && shown >= last) setFrame(0);
            setPlaying((p) => !p);
          }}
          className="rounded-lg bg-indigo-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-indigo-500"
        >
          {playing ? "⏸ Pause" : shown >= last && shown > 0 ? "↺ Rejouer" : "▶ Lancer"}
        </button>
        <input
          type="range"
          aria-label="Temps"
          min={0}
          max={last}
          value={shown}
          onChange={(e) => {
            setPlaying(false);
            setFrame(Number(e.target.value));
          }}
          className="flex-1 accent-indigo-600"
        />
        <span className="w-16 text-right text-sm tabular-nums">{formatNumber(result.t[shown] ?? 0)} s</span>
      </div>
      {result.error && <p className="mt-2 text-sm text-amber-600">Simulation arrêtée : {result.error}.</p>}

      <ParamSliders
        params={block.params}
        values={values}
        onChange={(name, value) => {
          setValues((v) => ({ ...v, [name]: value }));
          setFrame(shown); // garde la position affichée si la nouvelle simulation est plus courte
        }}
      />
      <p className="mt-3 text-sm text-zinc-600 dark:text-zinc-400">👉 {block.caption}</p>
    </figure>
  );
}
