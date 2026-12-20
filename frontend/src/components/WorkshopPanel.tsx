"use client";

import { useCallback, useLayoutEffect, useRef, useState } from "react";
import { api, type Workshop } from "@/lib/api";
import { usePolling, useResource } from "@/lib/useResource";
import { estimateText, stepLabel } from "@/lib/workshop";
import { buttonClass } from "./blocks/Feedback";
import { ErrorBox } from "./ErrorBox";

/**
 * Préparations approfondies (atelier) proposées pour les questions sur une vraie image.
 * Plus longues et plus chères : l'auteur voit l'estimation et décide (sauf réglage auto).
 */
export function WorkshopPanel({ lessonId, onUpdated }: { lessonId: number; onUpdated: () => void }) {
  const latest = useRef(onUpdated);
  useLayoutEffect(() => {
    latest.current = onUpdated;
  });
  const wasRunning = useRef(false);
  const fetcher = useCallback(async () => {
    const list = await api.listWorkshops(lessonId);
    const running = list.some((w) => w.status === "running");
    // Fin d'une préparation : la leçon (corrigé réécrit) se recharge.
    if (wasRunning.current && !running) latest.current();
    wasRunning.current = running;
    return list;
  }, [lessonId]);
  const { data, reload, setData } = useResource(fetcher);
  const [error, setError] = useState<string | null>(null);
  const items = data ?? [];
  const running = items.some((w) => w.status === "running");

  usePolling(running, reload, 4000);

  const act = async (action: () => Promise<Workshop>) => {
    setError(null);
    try {
      const next = await action();
      if (next.status === "running") wasRunning.current = true;
      setData(items.map((w) => (w.id === next.id ? next : w)));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  const shown = items.filter((w) => w.status !== "declined");
  if (shown.length === 0) return null;

  return (
    <section aria-label="Préparation approfondie" className="grid gap-3">
      {shown.map((w) => (
        <div key={w.id} className="card grid gap-2 text-sm">
          <p className="font-display text-lg font-bold">
            🔬 Préparation approfondie · question {w.block_index + 1}
          </p>
          {w.status === "proposed" && (
            <>
              <p>{w.reason}</p>
              <p>
                L&apos;IA ({w.estimate.ai}) examinerait la vraie image avec des outils (zoom, métadonnées,
                contraste), dans un processus isolé, puis réécrirait le corrigé d&apos;après ce qu&apos;elle a
                vraiment vu. <strong>C&apos;est plus long et plus cher qu&apos;une leçon :</strong>{" "}
                {estimateText(w.estimate)}.
              </p>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  className={buttonClass}
                  onClick={() => act(() => api.startWorkshop(w.id))}
                >
                  Lancer la préparation
                </button>
                <button
                  type="button"
                  className="btn btn-ghost"
                  onClick={() => act(() => api.declineWorkshop(w.id))}
                >
                  Pas maintenant
                </button>
              </div>
              <p className="text-xs text-zinc-500">
                Pour ne plus avoir à valider : Réglages › Atelier des exercices.
              </p>
            </>
          )}
          {w.status === "running" && (
            <p role="status">L&apos;IA examine l&apos;image… ({estimateText(w.estimate).split(" · ")[0]})</p>
          )}
          {w.status === "failed" && (
            <>
              <ErrorBox message={`La préparation a échoué : ${w.error ?? "erreur inconnue"}`} />
              <button
                type="button"
                className={`${buttonClass} w-fit`}
                onClick={() => act(() => api.startWorkshop(w.id))}
              >
                Relancer
              </button>
            </>
          )}
          {w.status === "done" && (
            <details>
              <summary className="cursor-pointer">
                ✅ Corrigé réécrit après {w.steps.length - 1} étape{w.steps.length > 2 ? "s" : ""}{" "}
                d&apos;examen
              </summary>
              <ol className="mt-2 ml-5 list-decimal grid gap-1">
                {w.steps.map((s, i) => (
                  <li key={i}>
                    <strong>{stepLabel(s)}</strong>
                    {s.result && <> : {s.result}</>}
                    {s.finding && <span className="block text-zinc-500">Appris : {s.finding}</span>}
                    {s.doubts && s.doubts.length > 0 && (
                      <span className="block text-zinc-500">Reste incertain : {s.doubts.join(" ; ")}</span>
                    )}
                  </li>
                ))}
              </ol>
            </details>
          )}
        </div>
      ))}
      {error && <ErrorBox message={error} />}
    </section>
  );
}
