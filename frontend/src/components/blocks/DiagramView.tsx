"use client";

import { useEffect, useId, useState } from "react";
import type { DiagramBlock } from "@/lib/blocks";
import { repairMermaid } from "@/lib/mermaid";

export function DiagramView({ block }: { block: DiagramBlock }) {
  const id = useId().replace(/[^a-zA-Z0-9]/g, "");
  const [svg, setSvg] = useState<string | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const mermaid = (await import("mermaid")).default;
        const dark = window.matchMedia("(prefers-color-scheme: dark)").matches;
        // suppressErrorRendering : sans lui, Mermaid ajoute son message d'erreur en bas de la page.
        mermaid.initialize({
          startOnLoad: false,
          theme: dark ? "dark" : "default",
          securityLevel: "strict",
          suppressErrorRendering: true,
        });
        const { svg } = await mermaid.render(`mmd${id}`, repairMermaid(block.mermaid));
        if (!cancelled) setSvg(svg);
      } catch {
        if (!cancelled) setError(true);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [block.mermaid, id]);

  return (
    <figure className="my-2">
      {error ? (
        <pre className="overflow-x-auto rounded bg-zinc-100 p-3 text-xs dark:bg-zinc-900">
          {block.mermaid}
        </pre>
      ) : svg ? (
        <div className="flex justify-center overflow-x-auto" dangerouslySetInnerHTML={{ __html: svg }} />
      ) : (
        <p className="text-sm text-zinc-500">Chargement du schéma…</p>
      )}
      {block.caption && (
        <figcaption className="text-center text-sm text-zinc-500">{block.caption}</figcaption>
      )}
    </figure>
  );
}
