"use client";

import { useState } from "react";
import { api, type Lesson } from "@/lib/api";
import { canWrite } from "@/lib/coauthors";
import { PaperCard } from "./PaperCard";

/** « Pour aller plus loin » : papiers cités dans la leçon et lectures proposées. */
export function LessonReading({ lesson, onChange }: { lesson: Lesson; onChange: (l: Lesson) => void }) {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const cited = lesson.papers.filter((p) => p.cited);
  const suggested = lesson.papers.filter((p) => !p.cited);
  const owner = canWrite(lesson.role);
  if (!owner && lesson.papers.length === 0) return null;

  const search = async () => {
    setPending(true);
    setError(null);
    try {
      onChange(await api.suggestPapers(lesson.id));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setPending(false);
    }
  };

  return (
    <section aria-label="Pour aller plus loin" className="grid gap-3">
      <h2 className="text-lg font-semibold">📄 Pour aller plus loin</h2>
      {cited.length > 0 && (
        <>
          <p className="text-sm text-zinc-500">Papiers cités dans la leçon :</p>
          <ul className="grid gap-2">
            {cited.map((p) => (
              <PaperCard key={p.url} paper={p} />
            ))}
          </ul>
        </>
      )}
      {suggested.length > 0 && (
        <ul className="grid gap-2">
          {suggested.map((p) => (
            <PaperCard key={p.url} paper={p} reason={p.reason} />
          ))}
        </ul>
      )}
      {owner && (
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <button
            type="button"
            onClick={search}
            disabled={pending}
            className="w-fit rounded-lg border border-indigo-300 px-3 py-1.5 text-indigo-700 hover:bg-indigo-50 disabled:opacity-50 dark:border-indigo-800 dark:text-indigo-300 dark:hover:bg-indigo-950"
          >
            {pending
              ? "Recherche de papiers…"
              : suggested.length > 0
                ? "Proposer d'autres lectures"
                : "Trouver des papiers scientifiques sur cette leçon"}
          </button>
          <span className="text-zinc-500">Vrais papiers (Semantic Scholar, arXiv), choisis par ton IA.</span>
        </div>
      )}
      {error && <p className="text-sm text-red-600">{error}</p>}
    </section>
  );
}
