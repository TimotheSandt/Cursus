"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useState, type FormEvent } from "react";
import { api, type Course } from "@/lib/api";
import { plainPreview, progressOf, statusInfo } from "@/lib/exercises";
import { useResource } from "@/lib/useResource";
import { ErrorBox } from "./ErrorBox";

/** Chapitres (modules de leçons) du cours, pour y rattacher un exercice. */
export function chapterOptions(course: Course): { id: number; label: string }[] {
  return course.levels.flatMap((lv) =>
    lv.modules
      .filter((m) => m.kind === "module")
      .map((m) => ({ id: m.id, label: course.levels.length > 1 ? `${lv.title} › ${m.title}` : m.title })),
  );
}

/**
 * Exercices du cours (EXE-*) : chacun a son dossier de fichiers et son assistant de
 * discussion. Ceux de l'auteur viennent avec le cours partagé ; chacun peut ajouter les siens.
 */
export function CourseExercises({ course }: { course: Course }) {
  const router = useRouter();
  const {
    data: exercises,
    error,
    reload,
  } = useResource(useCallback(() => api.listExercises(course.id), [course.id]));
  const [open, setOpen] = useState(false);
  const [title, setTitle] = useState("");
  const [busy, setBusy] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  const create = async (e: FormEvent) => {
    e.preventDefault();
    if (!title.trim() || busy) return;
    setBusy(true);
    setCreateError(null);
    try {
      // Juste un nom : l'énoncé, les documents et la discussion se font dans la page de
      // l'exercice, et l'IA trouve seule son chapitre.
      const made = await api.createExercise(course.id, { title: title.trim() });
      router.push(`/courses/${course.id}/exercices/${made.id}`);
    } catch (err) {
      setCreateError(err instanceof Error ? err.message : String(err));
      setBusy(false);
    }
  };

  const counts = progressOf(exercises ?? []);
  return (
    <section className="card grid min-w-0 gap-3" aria-labelledby="exercices" data-testid="course-exercises">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="exercices" className="font-sans text-lg font-bold">
          📝 Exercices
        </h2>
        {exercises && exercises.length > 0 && (
          <p className="text-sm text-zinc-500">
            {counts.fait} fait{counts.fait > 1 ? "s" : ""} · {counts.en_cours} en cours · {counts.a_faire} à
            faire
          </p>
        )}
      </div>
      <p className="text-sm text-zinc-500">
        Donne un nom à l&apos;exercice, puis dépose l&apos;énoncé et tes fichiers (code, SQL, PDF…) ou discute
        avec l&apos;assistant : il te conseille et t&apos;aide quand tu bloques, sans faire l&apos;exercice à
        ta place sauf si tu le lui demandes.
      </p>
      {error && <ErrorBox message={error} onRetry={reload} />}
      {exercises && exercises.length > 0 && (
        <ul className="grid gap-2">
          {exercises.map((ex) => {
            const s = statusInfo(ex.status);
            return (
              <li key={ex.id}>
                <Link
                  href={`/courses/${course.id}/exercices/${ex.id}`}
                  className="flex items-center gap-3 rounded-lg border border-zinc-200 px-3 py-2 hover:border-indigo-400 dark:border-zinc-800"
                >
                  <span className={`tag ${s.tag}`} title={s.label}>
                    {s.icon} {s.label}
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="line-clamp-1 font-medium break-words">{ex.title}</span>
                    {ex.statement && (
                      <span className="line-clamp-1 text-sm break-words text-zinc-500">
                        {plainPreview(ex.statement)}
                      </span>
                    )}
                  </span>
                  <span className="shrink-0 text-xs text-zinc-500">
                    {ex.file_count > 0 && `📁 ${ex.file_count}`}
                    {ex.message_count > 0 && ` · 💬 ${ex.message_count}`}
                    {!ex.mine && " · du cours"}
                  </span>
                </Link>
              </li>
            );
          })}
        </ul>
      )}
      {exercises && exercises.length === 0 && !open && (
        <p className="text-sm text-zinc-500">Aucun exercice pour l&apos;instant.</p>
      )}
      {open ? (
        <form onSubmit={create} className="grid gap-2" aria-label="Nouvel exercice">
          <input
            className="input"
            aria-label="Nom de l'exercice"
            placeholder="Nom de l'exercice (ex. TP 3 : jointures)"
            value={title}
            maxLength={200}
            onChange={(e) => setTitle(e.target.value)}
            autoFocus
          />
          <p className="text-xs text-zinc-500">Le chapitre de l&apos;exercice est trouvé par l&apos;IA.</p>
          {createError && <ErrorBox message={createError} />}
          <div className="flex gap-2">
            <button type="submit" className="btn btn-rust btn-sm" disabled={busy || !title.trim()}>
              Créer et ouvrir
            </button>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setOpen(false)}>
              Annuler
            </button>
          </div>
        </form>
      ) : (
        course.role !== "visitor" && (
          <button type="button" className="btn btn-ghost btn-sm w-fit" onClick={() => setOpen(true)}>
            ＋ Nouvel exercice
          </button>
        )
      )}
    </section>
  );
}
