import type { CourseLevel } from "@/lib/api";
import { MasteryTag } from "./MasteryTag";

/** Maîtrise de chaque notion d'un niveau (M05) : à venir → découverte → compétent → maîtrisé. */
export function NotionsMastery({ level }: { level: CourseLevel }) {
  const states = level.mastery.length
    ? level.mastery
    : level.notions.map((n) => ({ notion: n, mastery: "a_venir" as const }));
  const mastered = states.filter((s) => s.mastery === "maitrise").length;
  return (
    <div className="grid gap-1.5">
      <p className="text-sm text-zinc-500">
        Maîtrise des notions · {mastered}/{states.length}
      </p>
      <ul className="grid gap-1.5 text-sm" aria-label="Maîtrise des notions">
        {states.map((s) => (
          <li key={s.notion} className="flex items-center justify-between gap-2">
            <span>{s.notion}</span>
            <MasteryTag mastery={s.mastery} />
          </li>
        ))}
      </ul>
    </div>
  );
}
