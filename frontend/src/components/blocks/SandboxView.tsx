"use client";

import { useEffect, useRef, useState } from "react";
import type { SandboxBlock } from "@/lib/blocks";
import { Markdown } from "./Markdown";

/**
 * Politique de sécurité injectée dans le document : aucun accès réseau, aucune ressource
 * externe. Combinée à sandbox="allow-scripts" (sans allow-same-origin), le code généré
 * ne peut lire ni l'application, ni ses cookies, ni l'API.
 * Limite connue : une CSP ne peut pas empêcher le cadre de naviguer lui-même vers une autre
 * page (window.location) ; voir docs/GAPS.md.
 */
const CSP =
  "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; font-src data:; connect-src 'none'; form-action 'none'; base-uri 'none'; frame-src 'none'";

/**
 * La CSP est toujours placée en tête d'un <head> que nous écrivons nous-mêmes, avant le
 * contenu généré. Le parseur HTML ignore les <html>/<head> en double d'un document complet,
 * et une CSP déclarée plus loin ne peut qu'ajouter des restrictions : la nôtre s'applique
 * quoi que contienne `html`.
 */
export function buildSandboxDocument(html: string): string {
  const head = `<meta http-equiv="Content-Security-Policy" content="${CSP}"><meta charset="utf-8"><style>body{font-family:system-ui,sans-serif;margin:0;padding:12px}</style>`;
  return `<!doctype html><html><head>${head}</head><body>${html}</body></html>`;
}

export function SandboxView({
  block,
  onAnswered,
}: {
  block: SandboxBlock;
  onAnswered: (correct: boolean) => void;
}) {
  const frame = useRef<HTMLIFrameElement>(null);
  const [result, setResult] = useState<boolean | null>(null);
  const answered = useRef(false);
  // Le dernier onAnswered, sans réinstaller l'écouteur à chaque rendu du parent.
  const onAnsweredRef = useRef(onAnswered);
  useEffect(() => {
    onAnsweredRef.current = onAnswered;
  }, [onAnswered]);

  useEffect(() => {
    if (!block.is_exercise) return;
    const listener = (event: MessageEvent) => {
      if (event.source !== frame.current?.contentWindow) return;
      const data = event.data as { type?: unknown; correct?: unknown } | null;
      if (data?.type !== "cursus:result" || typeof data.correct !== "boolean") return;
      if (answered.current) return;
      answered.current = true;
      setResult(data.correct);
      onAnsweredRef.current(data.correct);
    };
    window.addEventListener("message", listener);
    return () => window.removeEventListener("message", listener);
  }, [block.is_exercise]);

  return (
    <figure className="rounded-xl border border-zinc-200 p-4 dark:border-zinc-800">
      <figcaption className="mb-2 font-semibold">{block.title}</figcaption>
      <Markdown>{block.instructions}</Markdown>
      <iframe
        ref={frame}
        title={block.title}
        sandbox="allow-scripts"
        srcDoc={buildSandboxDocument(block.html)}
        style={{ height: block.height }}
        className="mt-3 w-full rounded-lg border border-zinc-200 bg-white dark:border-zinc-800"
      />
      {block.is_exercise && result !== null && (
        <p
          role="status"
          className={`mt-2 text-sm font-semibold ${result ? "text-emerald-600" : "text-amber-600"}`}
        >
          {result ? "Bravo, défi réussi !" : "Raté cette fois, mais tu peux continuer à jouer."}
        </p>
      )}
      {block.is_exercise && result === null && (
        <button
          type="button"
          className="mt-2 text-sm text-zinc-500 hover:underline"
          onClick={() => {
            answered.current = true;
            setResult(false);
            onAnswered(false);
          }}
        >
          Passer ce défi
        </button>
      )}
    </figure>
  );
}
