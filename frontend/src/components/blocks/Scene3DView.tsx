"use client";

import dynamic from "next/dynamic";
import { useState } from "react";
import { defaultParams, type Scene3DBlock } from "@/lib/blocks";
import { ParamSliders } from "./ParamSliders";

// three.js est lourd et n'a de sens que dans le navigateur : chargé à la demande.
const Scene3DCanvas = dynamic(() => import("./Scene3DCanvas"), {
  ssr: false,
  loading: () => <p className="p-4 text-sm text-zinc-500">Chargement de la scène 3D…</p>,
});

const sceneButton = "rounded border border-zinc-300 px-2 py-0.5 text-sm font-normal dark:border-zinc-700";

export function Scene3DView({ block }: { block: Scene3DBlock }) {
  const [values, setValues] = useState(() => defaultParams(block.params));
  const [playing, setPlaying] = useState(true);
  const [labelled, setLabelled] = useState(true);
  const surfaces = block.surfaces ?? [];
  // Légende : tous les noms, même ceux qu'une étiquette plus proche cache sur la scène.
  const legend = [
    ...surfaces.map((s) => ({
      label: s.label,
      color: `linear-gradient(90deg, ${s.color_low}, ${s.color_high})`,
    })),
    ...block.objects.map((o) => ({ label: o.label, color: o.color })),
  ].filter((e, i, all) => e.label && all.findIndex((o) => o.label === e.label && o.color === e.color) === i);
  const hasLabels = block.objects.some((o) => o.label);

  return (
    <figure className="rounded-xl border border-zinc-200 p-4 dark:border-zinc-800">
      <figcaption className="mb-2 flex items-center gap-3 font-semibold">
        {block.title}
        <span className="ml-auto flex shrink-0 gap-2">
          {hasLabels && (
            <button
              type="button"
              aria-pressed={labelled}
              onClick={() => setLabelled((l) => !l)}
              className={sceneButton}
            >
              {labelled ? "Cacher les noms" : "Montrer les noms"}
            </button>
          )}
          {block.animate && (
            <button type="button" onClick={() => setPlaying((p) => !p)} className={sceneButton}>
              {playing ? "⏸ Pause" : "▶ Lecture"}
            </button>
          )}
        </span>
      </figcaption>
      <div
        className="h-80 w-full overflow-hidden rounded-lg bg-zinc-50 dark:bg-zinc-900"
        data-testid="scene3d"
      >
        <Scene3DCanvas
          objects={block.objects}
          surfaces={surfaces}
          labelled={labelled}
          values={values}
          animate={block.animate}
          playing={playing}
          camera={block.camera}
        />
      </div>
      <p className="mt-1 text-xs text-zinc-500">Fais glisser pour tourner, molette pour zoomer.</p>
      {legend.length > 0 && (
        <ul aria-label="Légende" className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs">
          {legend.map((e, i) => (
            <li key={i} className="flex items-center gap-1.5">
              <span
                aria-hidden
                className="h-2.5 w-4 shrink-0 rounded-sm border border-black/10"
                style={{ background: e.color }}
              />
              {e.label}
            </li>
          ))}
        </ul>
      )}
      <ParamSliders
        params={block.params}
        values={values}
        onChange={(name, value) => setValues((v) => ({ ...v, [name]: value }))}
      />
      <p className="mt-3 text-sm text-zinc-600 dark:text-zinc-400">👉 {block.caption}</p>
    </figure>
  );
}
