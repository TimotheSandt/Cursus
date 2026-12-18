"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useState } from "react";
import { api, LEVEL_LABELS, levelRange } from "@/lib/api";
import { stepStatus } from "@/lib/steps";
import { usePolling, useResource } from "@/lib/useResource";
import { buttonClass } from "./blocks/Feedback";
import { ErrorBox } from "./ErrorBox";
import { PaperCard } from "./PaperCard";
import { SharePanel } from "./SharePanel";

export function CourseView() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const {
    data: course,
    error: loadError,
    reload: load,
    setData,
  } = useResource(useCallback(() => api.getCourse(Number(id)), [id]));
  const [actionError, setError] = useState<string | null>(null);
  const busy =
    course !== null &&
    (course.status === "planning" ||
      course.generating ||
      course.modules.some((m) => m.lessons.some((l) => l.generating)));
  usePolling(busy, load);
  const error = loadError ?? actionError;

  if (!course)
    return error ? <ErrorBox message={error} onRetry={load} /> : <p className="text-zinc-500">Chargement…</p>;

  const remove = async () => {
    if (!window.confirm(`Supprimer « ${course.title} » et ta progression ?`)) return;
    try {
      await api.deleteCourse(course.id);
      router.push("/");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  const generateAll = async () => {
    setError(null);
    try {
      setData(await api.generateCourse(course.id));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  const owner = course.role === "owner";
  const leave = async () => {
    if (!window.confirm(`Retirer « ${course.title} » de tes cours ? Ta progression sera gardée.`)) return;
    try {
      await api.unfollow(course.id);
      router.push("/");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };
  const followCourse = async () => {
    try {
      setData(await api.follow(course.id));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  const deleteLink = owner ? (
    <button type="button" onClick={remove} className="w-fit text-sm text-red-600 hover:underline">
      Supprimer ce cours
    </button>
  ) : course.role === "reader" ? (
    <button type="button" onClick={leave} className="w-fit text-sm text-red-600 hover:underline">
      Retirer de mes cours
    </button>
  ) : null;

  // Échec d'une relecture (réseau, session expirée, cours supprimé ailleurs) : on le montre
  // au lieu de laisser l'écran figé sur l'avancement.
  const refreshError = loadError && (
    <ErrorBox message={`Impossible de mettre à jour la page : ${loadError}`} onRetry={load} />
  );

  if (course.status === "planning") {
    return (
      <div className="grid gap-2 rounded-xl border border-dashed border-indigo-300 p-6 text-center dark:border-indigo-800">
        <p className="text-sm text-zinc-500">{levelRange(course.level, course.level_end)}</p>
        <p className="text-lg">✨ L&apos;IA prépare le plan de « {course.topic} »…</p>
        <p className="text-sm text-zinc-500">
          Ça prend en général une à deux minutes. Tu peux quitter la page, ça continue sans toi.
        </p>
        {refreshError}
      </div>
    );
  }
  if (course.status === "failed") {
    return (
      <div className="grid gap-4">
        <h1 className="text-2xl font-bold">{course.topic}</h1>
        <ErrorBox message={`La création du plan a échoué : ${course.error ?? "erreur inconnue"}`} />
        {owner && (
          <button type="button" className={`${buttonClass} w-fit`} onClick={generateAll}>
            Relancer
          </button>
        )}
        {actionError && <ErrorBox message={actionError} />}
        {deleteLink}
      </div>
    );
  }

  const missing = course.lessons_total - course.lessons_generated;
  const pct = course.lessons_total ? Math.round((course.lessons_generated / course.lessons_total) * 100) : 0;

  return (
    <>
      <header className="grid gap-2">
        <p className="text-sm text-zinc-500">
          {levelRange(course.level, course.level_end)} · {course.lessons_completed}/{course.lessons_total}{" "}
          étapes terminées
          {course.visibility === "public" && " · 🌍 public"}
          {course.role === "reader" && " · partagé avec toi"}
        </p>
        <h1 className="text-3xl font-bold tracking-tight">{course.title}</h1>
        <p className="text-zinc-600 dark:text-zinc-400">{course.description}</p>
        {course.documents.length > 0 && (
          <p className="text-sm text-zinc-500">
            📚 D&apos;après : {course.documents.map((d) => d.filename).join(", ")}
          </p>
        )}
        {course.papers.length > 0 && (
          <details className="text-sm">
            <summary className="cursor-pointer text-zinc-500">
              🔬 Appuyé sur {course.papers.length} papier{course.papers.length > 1 ? "s" : ""} scientifique
              {course.papers.length > 1 ? "s" : ""}
            </summary>
            <ul className="mt-2 grid gap-2">
              {course.papers.map((p, i) => (
                <PaperCard key={p.url} paper={p} label={`[P${i + 1}]`} />
              ))}
            </ul>
          </details>
        )}
        <div className="mt-2 flex flex-wrap items-center gap-3">
          {course.next_lesson_id && (
            <Link href={`/lessons/${course.next_lesson_id}`} className={buttonClass}>
              {course.lessons_completed ? "Reprendre" : "Commencer"}
            </Link>
          )}
          {course.role === "visitor" && (
            <button
              type="button"
              onClick={followCourse}
              className="rounded-lg px-4 py-2 font-medium text-indigo-600 hover:underline"
            >
              Ajouter à mes cours
            </button>
          )}
          {owner && missing > 0 && !course.generating && (
            <button
              type="button"
              onClick={generateAll}
              className="rounded-lg px-4 py-2 font-medium text-indigo-600 hover:underline"
            >
              {course.error ? "Reprendre la génération" : "Générer tout le cours"}
            </button>
          )}
        </div>
        {course.generating && (
          <div className="grid gap-1 text-sm" role="status">
            <p>
              ✨ Génération du cours : {course.lessons_generated}/{course.lessons_total} étapes écrites
            </p>
            <div className="h-1.5 overflow-hidden rounded-full bg-zinc-200 dark:bg-zinc-800">
              <div className="h-full bg-indigo-600 transition-all" style={{ width: `${pct}%` }} />
            </div>
          </div>
        )}
        {course.error && !course.generating && (
          <ErrorBox message={`La génération s'est arrêtée : ${course.error}`} />
        )}
        {actionError && <ErrorBox message={actionError} />}
        {refreshError}
      </header>

      {owner && <SharePanel course={course} onChange={setData} />}

      <ol className="grid gap-6">
        {course.modules.map((m, mi) => (
          <li key={m.id} className="rounded-xl border border-zinc-200 p-4 dark:border-zinc-800">
            <h2 className="flex flex-wrap items-baseline gap-2 text-lg font-semibold">
              {mi + 1}. {m.title}
              {m.level && course.level !== course.level_end && (
                <span className="rounded-full bg-zinc-100 px-2 py-0.5 text-xs font-normal text-zinc-600 dark:bg-zinc-800 dark:text-zinc-300">
                  {LEVEL_LABELS[m.level]}
                </span>
              )}
            </h2>
            <ul className="mt-1 list-disc pl-5 text-sm text-zinc-600 dark:text-zinc-400">
              {m.objectives.map((o) => (
                <li key={o}>{o}</li>
              ))}
            </ul>
            <ol className="mt-3 grid gap-1">
              {m.lessons.map((l) => {
                const { icon, note } = stepStatus(l, course.role);
                const content = (
                  <>
                    <span aria-hidden className="mt-0.5">
                      {icon}
                    </span>
                    <span>
                      <span className="font-medium">{l.title}</span>
                      <span className="block text-sm text-zinc-500">
                        {l.summary}
                        {note && <span className="italic"> · {note}</span>}
                      </span>
                    </span>
                  </>
                );
                return (
                  <li key={l.id} data-kind={l.kind}>
                    {l.locked ? (
                      <div className="flex items-start gap-3 rounded-lg p-2 opacity-60">{content}</div>
                    ) : (
                      <Link
                        href={`/lessons/${l.id}`}
                        className="flex items-start gap-3 rounded-lg p-2 hover:bg-zinc-50 dark:hover:bg-zinc-900"
                      >
                        {content}
                      </Link>
                    )}
                  </li>
                );
              })}
            </ol>
          </li>
        ))}
      </ol>

      {deleteLink}
    </>
  );
}
