"use client";

import { useState } from "react";
import { type CourseLevel, MASTERY_LABELS, type Mastery, type NotionState } from "@/lib/api";
import { MASTERY_ORDER, masteryCounts, notionLabel, previewNotions } from "@/lib/notions";

/** Maîtrise de chaque notion d'un niveau (M05) : à venir → découverte → compétent → maîtrisé. */
export function NotionsMastery({ level }: { level: CourseLevel }) {
  const states = level.mastery.length
    ? level.mastery
    : level.notions.map((n) => ({ notion: n, mastery: "a_venir" as const }));
  return <NotionList states={states} label="Maîtrise des notions" />;
}

const DOT: Record<Mastery, string> = {
  maitrise: "bg-emerald-600",
  competent: "bg-teal-600",
  decouverte: "bg-amber-400",
  a_venir: "border-2 border-zinc-300 dark:border-zinc-600",
};

/**
 * Liste de notions lisible même longue : une barre en segments résume la maîtrise, chaque notion
 * a une pastille de couleur (au lieu d'une étiquette), et au-delà de `limit` la liste se replie.
 */
export function NotionList({
  states,
  label,
  limit = 6,
}: {
  states: NotionState[];
  label: string;
  limit?: number;
}) {
  const [open, setOpen] = useState(false);
  const counts = masteryCounts(states);
  const shown = open || states.length <= limit ? states : previewNotions(states, limit);
  if (states.length === 0) return null;
  return (
    <div className="grid gap-3">
      <div className="grid gap-2">
        <p className="text-sm text-zinc-500">
          {label} · <b className="text-zinc-700 dark:text-zinc-300">{counts.maitrise}</b>/{states.length}{" "}
          maîtrisée{counts.maitrise > 1 ? "s" : ""}
        </p>
        <div className="flex h-2 overflow-hidden rounded-full bg-zinc-100 dark:bg-zinc-800" aria-hidden>
          {MASTERY_ORDER.filter((m) => m !== "a_venir").map((m) => (
            <span key={m} className={DOT[m]} style={{ width: `${(counts[m] / states.length) * 100}%` }} />
          ))}
        </div>
        <p className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-zinc-500">
          {MASTERY_ORDER.map((m) => (
            <span key={m} className="inline-flex items-center gap-1.5">
              <span className={`inline-block size-2.5 rounded-full ${DOT[m]}`} aria-hidden />
              {MASTERY_LABELS[m]} {counts[m]}
            </span>
          ))}
        </p>
      </div>
      <ul className="grid gap-2 text-sm" aria-label={label}>
        {shown.map((s) => (
          <li key={s.notion} className="flex items-start gap-2.5" title={MASTERY_LABELS[s.mastery]}>
            <span
              className={`mt-1.5 inline-block size-2.5 flex-none rounded-full ${DOT[s.mastery]}`}
              aria-hidden
            />
            <span className="leading-snug">
              {notionLabel(s.notion)}
              <span className="sr-only"> : {MASTERY_LABELS[s.mastery]}</span>
            </span>
          </li>
        ))}
      </ul>
      {states.length > limit && (
        <button
          type="button"
          className="w-fit text-sm font-semibold text-indigo-600 hover:underline dark:text-indigo-300"
          aria-expanded={open}
          onClick={() => setOpen((o) => !o)}
        >
          {open ? "Replier" : `Voir les ${states.length} notions`}
        </button>
      )}
    </div>
  );
}
