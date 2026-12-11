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

export function Scene3DView({ block }: { block: Scene3DBlock }) {
  const [values, setValues] = useState(() => defaultParams(block.params));
  const [playing, setPlaying] = useState(true);

  return (
    <figure className="rounded-xl border border-zinc-200 p-4 dark:border-zinc-800">
      <figcaption className="mb-2 flex items-center gap-3 font-semibold">
        {block.title}
        {block.animate && (
          <button
            type="button"
            onClick={() => setPlaying((p) => !p)}
            className="ml-auto rounded border border-zinc-300 px-2 py-0.5 text-sm font-normal dark:border-zinc-700"
          >
            {playing ? "⏸ Pause" : "▶ Lecture"}
          </button>
        )}
      </figcaption>
      <div
        className="h-80 w-full overflow-hidden rounded-lg bg-zinc-50 dark:bg-zinc-900"
        data-testid="scene3d"
      >
        <Scene3DCanvas
          objects={block.objects}
          values={values}
          animate={block.animate}
          playing={playing}
          camera={block.camera}
        />
      </div>
      <p className="mt-1 text-xs text-zinc-500">Fais glisser pour tourner, molette pour zoomer.</p>
      <ParamSliders
        params={block.params}
        values={values}
        onChange={(name, value) => setValues((v) => ({ ...v, [name]: value }))}
      />
      <p className="mt-3 text-sm text-zinc-600 dark:text-zinc-400">👉 {block.caption}</p>
    </figure>
  );
}
