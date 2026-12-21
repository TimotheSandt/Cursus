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
  const [statement, setStatement] = useState("");
  const [chapter, setChapter] = useState("");
  const [follows, setFollows] = useState("");
  const [busy, setBusy] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);
  const chapters = chapterOptions(course);

  const create = async (e: FormEvent) => {
    e.preventDefault();
    if (!title.trim() || busy) return;
    setBusy(true);
    setCreateError(null);
    try {
      const made = await api.createExercise(course.id, {
        title: title.trim(),
        statement,
        module_id: chapter ? Number(chapter) : null,
        follows_id: follows ? Number(follows) : null,
      });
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
        Dépose l&apos;énoncé et tes fichiers (code, SQL, PDF…) : l&apos;assistant te conseille et t&apos;aide
        quand tu bloques, sans faire l&apos;exercice à ta place sauf si tu le lui demandes.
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
            aria-label="Titre de l'exercice"
            placeholder="Titre (ex. TP 3 : jointures)"
            value={title}
            maxLength={200}
            onChange={(e) => setTitle(e.target.value)}
            autoFocus
          />
          <textarea
            className="input min-h-24"
            aria-label="Énoncé"
            placeholder="Énoncé (facultatif si tu le déposes en fichier)"
            value={statement}
            maxLength={20000}
            onChange={(e) => setStatement(e.target.value)}
          />
          <div className="flex flex-wrap gap-2">
            {chapters.length > 0 && (
              <select
                className="input py-1 text-sm"
                aria-label="Chapitre lié"
                value={chapter}
                onChange={(e) => setChapter(e.target.value)}
              >
                <option value="">Chapitre : aucun</option>
                {chapters.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.label}
                  </option>
                ))}
              </select>
            )}
            {exercises && exercises.length > 0 && (
              <select
                className="input py-1 text-sm"
                aria-label="Suite de l'exercice"
                value={follows}
                onChange={(e) => setFollows(e.target.value)}
              >
                <option value="">Suite de : aucun</option>
                {exercises.map((ex) => (
                  <option key={ex.id} value={ex.id}>
                    {ex.title}
                  </option>
                ))}
              </select>
            )}
          </div>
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
