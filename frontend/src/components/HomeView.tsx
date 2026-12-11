"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useState } from "react";
import { api, type Level, LEVEL_LABELS } from "@/lib/api";
import { useResource } from "@/lib/useResource";
import { buttonClass } from "./blocks/Feedback";
import { ErrorBox } from "./ErrorBox";

const SUGGESTIONS = [
  "L'électricité",
  "La théorie des couleurs",
  "Les bases de Blender",
  "La mécanique newtonienne",
];

export function HomeView() {
  const router = useRouter();
  const {
    data: courses,
    error: loadError,
    reload: load,
  } = useResource(useCallback(() => api.listCourses(), []));
  const { data: documents } = useResource(useCallback(() => api.listDocuments(), []));
  const [selected, setSelected] = useState<number[]>([]);
  const [topic, setTopic] = useState("");
  const [level, setLevel] = useState<Level>("debutant");
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  const create = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreating(true);
    setCreateError(null);
    try {
      const course = await api.createCourse(topic.trim(), level, selected);
      router.push(`/courses/${course.id}`);
    } catch (err) {
      setCreateError(err instanceof Error ? err.message : String(err));
      setCreating(false);
    }
  };

  return (
    <>
      <section className="grid gap-4">
        <h1 className="text-3xl font-bold tracking-tight">Qu&apos;as-tu envie d&apos;apprendre ?</h1>
        <form
          onSubmit={create}
          className="grid gap-3 rounded-xl border border-zinc-200 p-4 dark:border-zinc-800"
        >
          <input
            aria-label="Sujet"
            placeholder="Ex. : la loi d'Ohm, l'histoire de l'art, les shaders…"
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            disabled={creating}
            className="rounded-lg border-2 border-zinc-300 bg-transparent px-3 py-2 dark:border-zinc-700"
          />
          <div className="flex flex-wrap gap-2 text-sm">
            {SUGGESTIONS.map((s) => (
              <button
                key={s}
                type="button"
                disabled={creating}
                onClick={() => setTopic(s)}
                className="rounded-full border border-zinc-300 px-3 py-1 hover:border-indigo-400 dark:border-zinc-700"
              >
                {s}
              </button>
            ))}
          </div>
          {documents && documents.length > 0 && (
            <fieldset className="grid gap-1 text-sm">
              <legend className="mb-1 text-zinc-600 dark:text-zinc-400">
                Partir de mes documents (facultatif) :
              </legend>
              {documents.map((d) => (
                <label key={d.id} className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    disabled={creating}
                    checked={selected.includes(d.id)}
                    onChange={(e) =>
                      setSelected((s) => (e.target.checked ? [...s, d.id] : s.filter((id) => id !== d.id)))
                    }
                    className="accent-indigo-600"
                  />
                  📄 {d.filename}
                </label>
              ))}
            </fieldset>
          )}
          <div className="flex flex-wrap items-center gap-3">
            <select
              aria-label="Niveau"
              value={level}
              onChange={(e) => setLevel(e.target.value as Level)}
              disabled={creating}
              className="rounded-lg border-2 border-zinc-300 bg-transparent px-3 py-2 dark:border-zinc-700"
            >
              {Object.entries(LEVEL_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
            <button type="submit" className={buttonClass} disabled={creating || topic.trim().length < 2}>
              {creating ? "L'IA prépare ton parcours…" : "Créer le cours"}
            </button>
          </div>
          {creating && <p className="text-sm text-zinc-500">Ça peut prendre une minute.</p>}
          {createError && <ErrorBox message={createError} />}
        </form>
      </section>

      <section className="grid gap-3">
        <h2 className="text-xl font-semibold">Mes cours</h2>
        {loadError && <ErrorBox message={loadError} onRetry={load} />}
        {courses === null && !loadError && <p className="text-zinc-500">Chargement…</p>}
        {courses?.length === 0 && (
          <p className="text-zinc-500">Aucun cours pour l&apos;instant. Lance-toi !</p>
        )}
        <ul className="grid gap-3">
          {courses?.map((c) => {
            const pct = c.lessons_total ? Math.round((c.lessons_completed / c.lessons_total) * 100) : 0;
            return (
              <li key={c.id} className="rounded-xl border border-zinc-200 p-4 dark:border-zinc-800">
                <Link href={`/courses/${c.id}`} className="text-lg font-semibold hover:text-indigo-600">
                  {c.title}
                </Link>
                <p className="text-sm text-zinc-500">
                  {LEVEL_LABELS[c.level]} · {c.lessons_completed}/{c.lessons_total} leçons
                </p>
                <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-zinc-200 dark:bg-zinc-800">
                  <div className="h-full bg-indigo-600" style={{ width: `${pct}%` }} />
                </div>
                {c.next_lesson_id && (
                  <Link
                    href={`/lessons/${c.next_lesson_id}`}
                    className="mt-3 inline-block text-sm font-medium text-indigo-600 hover:underline"
                  >
                    {c.lessons_completed ? "Reprendre →" : "Commencer →"}
                  </Link>
                )}
              </li>
            );
          })}
        </ul>
      </section>
    </>
  );
}
