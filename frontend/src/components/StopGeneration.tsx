"use client";

import { useState } from "react";
import { api, type Course } from "@/lib/api";

/**
 * Arrête tout ce que l'IA écrit sur le cours (GEN-03). Pas de confirmation : rien d'écrit n'est
 * perdu, et la suite se reprend. L'arrêt peut prendre quelques secondes.
 */
export function StopButton({
  courseId,
  onStopped,
  label = "Arrêter la génération",
  hint = "Ce qui est déjà écrit reste ; l'étape en cours d'écriture sera abandonnée.",
  className = "",
}: {
  courseId: number;
  onStopped: (course: Course) => void;
  label?: string;
  hint?: string;
  className?: string;
}) {
  const [stopping, setStopping] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const stop = async () => {
    setStopping(true);
    setError(null);
    try {
      onStopped(await api.stopGeneration(courseId));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setStopping(false);
    }
  };

  return (
    <div className={`flex flex-wrap items-center gap-x-3 gap-y-1 ${className}`}>
      <button type="button" className="btn btn-ghost btn-sm" onClick={stop} disabled={stopping}>
        {stopping ? "Arrêt en cours…" : `⏹ ${label}`}
      </button>
      <span className="text-sm text-zinc-500">{hint}</span>
      {error && (
        <p role="alert" className="w-full text-sm text-red-600">
          {error}
        </p>
      )}
    </div>
  );
}

/** Bilan d'un arrêt : ce qui a été abandonné ou gardé. Ce n'est pas une panne, donc pas en rouge. */
export function StoppedNote({ text, title = "Génération arrêtée." }: { text: string; title?: string }) {
  return (
    <p
      role="status"
      className="rounded-lg border border-zinc-300 bg-zinc-50 p-3 text-sm text-zinc-700 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-300"
    >
      ⏹ <strong>{title}</strong> {text}
    </p>
  );
}
