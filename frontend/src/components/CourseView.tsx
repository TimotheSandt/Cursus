"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useState } from "react";
import { api, LEVEL_LABELS } from "@/lib/api";
import { useResource } from "@/lib/useResource";
import { buttonClass } from "./blocks/Feedback";
import { ErrorBox } from "./ErrorBox";

export function CourseView() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const {
    data: course,
    error: loadError,
    reload: load,
  } = useResource(useCallback(() => api.getCourse(Number(id)), [id]));
  const [deleteError, setError] = useState<string | null>(null);
  const error = loadError ?? deleteError;

  if (error) return <ErrorBox message={error} onRetry={load} />;
  if (!course) return <p className="text-zinc-500">Chargement…</p>;

  const remove = async () => {
    if (!window.confirm(`Supprimer « ${course.title} » et ta progression ?`)) return;
    try {
      await api.deleteCourse(course.id);
      router.push("/");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  return (
    <>
      <header className="grid gap-2">
        <p className="text-sm text-zinc-500">
          {LEVEL_LABELS[course.level]} · {course.lessons_completed}/{course.lessons_total} leçons terminées
        </p>
        <h1 className="text-3xl font-bold tracking-tight">{course.title}</h1>
        <p className="text-zinc-600 dark:text-zinc-400">{course.description}</p>
        {course.documents.length > 0 && (
          <p className="text-sm text-zinc-500">
            📚 D&apos;après : {course.documents.map((d) => d.filename).join(", ")}
          </p>
        )}
        {course.next_lesson_id && (
          <Link href={`/lessons/${course.next_lesson_id}`} className={`${buttonClass} mt-2 w-fit`}>
            {course.lessons_completed ? "Reprendre" : "Commencer"}
          </Link>
        )}
      </header>

      <ol className="grid gap-6">
        {course.modules.map((m, mi) => (
          <li key={m.id} className="rounded-xl border border-zinc-200 p-4 dark:border-zinc-800">
            <h2 className="text-lg font-semibold">
              {mi + 1}. {m.title}
            </h2>
            <ul className="mt-1 list-disc pl-5 text-sm text-zinc-600 dark:text-zinc-400">
              {m.objectives.map((o) => (
                <li key={o}>{o}</li>
              ))}
            </ul>
            <ol className="mt-3 grid gap-1">
              {m.lessons.map((l) => (
                <li key={l.id}>
                  <Link
                    href={`/lessons/${l.id}`}
                    className="flex items-start gap-3 rounded-lg p-2 hover:bg-zinc-50 dark:hover:bg-zinc-900"
                  >
                    <span aria-hidden className="mt-0.5">
                      {l.completed ? "✅" : "⚪"}
                    </span>
                    <span>
                      <span className="font-medium">{l.title}</span>
                      <span className="block text-sm text-zinc-500">{l.summary}</span>
                    </span>
                  </Link>
                </li>
              ))}
            </ol>
          </li>
        ))}
      </ol>

      <button type="button" onClick={remove} className="w-fit text-sm text-red-600 hover:underline">
        Supprimer ce cours
      </button>
    </>
  );
}
