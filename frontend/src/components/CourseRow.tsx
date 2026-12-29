import Link from "next/link";
import { type CourseSummary, levelRange } from "@/lib/api";
import { isChapters } from "@/lib/courseFormat";

/**
 * Ligne d'un cours (accueil, « Parcours ») ; `due` : erreurs à réviser aujourd'hui.
 * `compact` : dans une grille à plusieurs colonnes, l'avancée passe sous le titre.
 */
export function CourseRow({
  course: c,
  due = 0,
  compact = false,
}: {
  course: CourseSummary;
  due?: number;
  compact?: boolean;
}) {
  const pct = c.steps_total ? Math.round((c.steps_completed / c.steps_total) * 100) : 0;
  const status =
    c.status === "planning"
      ? "✨ l'IA prépare le plan…"
      : c.status === "waiting"
        ? "✍️ à écrire dans ton app Claude"
        : c.status === "failed"
          ? "⚠️ création échouée"
          : c.generating
            ? `✨ génération ${c.lessons_generated}/${c.lessons_total}`
            : isChapters(c.format)
              ? `${c.lessons_total} points à réviser`
              : `${c.steps_completed}/${c.steps_total} étapes`;
  const chapters = isChapters(c.format);
  return (
    <li>
      <Link
        href={`/courses/${c.id}`}
        className="card flex h-full flex-wrap items-center gap-x-6 gap-y-3 transition-colors hover:border-zinc-400"
      >
        <span className="grid min-w-48 flex-1 gap-1.5">
          <span className="flex flex-wrap items-center gap-2">
            <span className="tag">{chapters ? "Cours" : levelRange(c.level, c.level_end)}</span>
            {!!c.paths?.length && <span className="tag">🔀 {c.paths.length} chemins</span>}
            {c.visibility === "public" && <span className="tag tag-teal">public</span>}
            {c.role === "author" && <span className="tag tag-teal">co-auteur</span>}
            {c.role === "reader" && <span className="tag">partagé avec toi</span>}
            {due > 0 && <span className="tag tag-rust">🔁 {due} à réviser</span>}
          </span>
          <span className="font-display text-xl font-bold text-indigo-600 dark:text-indigo-300">
            {c.title}
          </span>
        </span>
        <span className={`grid w-full gap-1.5 ${compact ? "" : "sm:w-48"}`}>
          {!chapters && (
            <span className="bar" aria-hidden>
              <span style={{ width: `${pct}%` }} />
            </span>
          )}
          <span className="text-sm text-zinc-500">{status}</span>
        </span>
      </Link>
    </li>
  );
}
