"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useState } from "react";
import { api, type CourseLevel, LEVEL_LABELS, levelRange, type Role } from "@/lib/api";
import { courseBusy, currentLevel, levelsProgress, validatedLabel } from "@/lib/levels";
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
  const busy = course !== null && courseBusy(course);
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
  const failedLevels = course.levels.some((l) => l.status === "failed");
  const progress = levelsProgress(course.levels);
  const current = currentLevel(course.levels);
  const pct = course.lessons_total ? Math.round((course.lessons_generated / course.lessons_total) * 100) : 0;

  return (
    <>
      <header className="grid gap-2">
        <p className="text-sm text-zinc-500">
          {levelRange(course.level, course.level_end)}
          {progress.total > 0 && ` · ${progress.validated}/${progress.total} niveaux validés`} ·{" "}
          {course.lessons_completed}/{course.lessons_total} étapes terminées
          {course.visibility === "public" && " · 🌍 public"}
          {course.role === "reader" && " · partagé avec toi"}
        </p>
        <h1 className="text-3xl font-bold tracking-tight">{course.title}</h1>
        <p className="text-zinc-600 dark:text-zinc-400">{course.description}</p>
        {course.brief && (
          <details className="text-sm">
            <summary className="cursor-pointer text-zinc-500">Ce que tu as demandé (cadrage)</summary>
            <p className="mt-1 whitespace-pre-line text-zinc-600 dark:text-zinc-400">{course.brief}</p>
          </details>
        )}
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
          {owner && (missing > 0 || failedLevels) && !course.generating && (
            <button
              type="button"
              onClick={generateAll}
              className="rounded-lg px-4 py-2 font-medium text-indigo-600 hover:underline"
            >
              {course.error ? "Reprendre la génération" : "Générer le cours entier"}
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

      <section className="grid gap-4" aria-labelledby="niveaux">
        <h2 id="niveaux" className="text-xl font-semibold">
          Les niveaux du parcours
        </h2>
        {course.levels.length === 0 && (
          <p className="text-zinc-500">✨ L&apos;IA prépare les niveaux du parcours…</p>
        )}
        <ol className="grid gap-6">
          {course.levels.map((level, i) => (
            <LevelCard
              key={level.id}
              courseId={course.id}
              level={level}
              index={i}
              current={current?.id === level.id}
              role={course.role}
            />
          ))}
        </ol>
      </section>

      {deleteLink}
    </>
  );
}

/** Carte d'un niveau : un cours complet à part entière, menant à sa page. */
function LevelCard({
  courseId,
  level,
  index,
  current,
  role,
}: {
  courseId: number;
  level: CourseLevel;
  index: number;
  current: boolean;
  role: Role;
}) {
  const validated = validatedLabel(level);
  const pct = level.lessons_total ? Math.round((level.lessons_completed / level.lessons_total) * 100) : 0;
  const border = validated
    ? "border-emerald-400 dark:border-emerald-700"
    : current
      ? "border-indigo-400 dark:border-indigo-700"
      : "border-zinc-200 dark:border-zinc-800";
  return (
    <li data-level={level.level}>
      <Link
        href={`/courses/${courseId}/niveaux/${level.id}`}
        className={`grid gap-2 rounded-xl border-2 p-5 hover:bg-zinc-50 dark:hover:bg-zinc-900 ${border}`}
      >
        <p className="flex flex-wrap items-center gap-2 text-sm">
          <span className="font-semibold text-zinc-500">Niveau {index + 1}</span>
          <span className="rounded-full bg-zinc-100 px-2 py-0.5 text-xs text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300">
            {LEVEL_LABELS[level.level]}
          </span>
          {validated && (
            <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-xs font-medium text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300">
              {validated}
            </span>
          )}
          {current && !validated && <span className="text-xs text-indigo-600">← tu en es là</span>}
        </p>
        <h3 className="text-xl font-semibold">{level.title}</h3>
        {level.description && <p className="text-zinc-600 dark:text-zinc-400">{level.description}</p>}
        {level.notions.length > 0 && (
          <ul className="flex flex-wrap gap-1.5 text-xs" aria-label="Notions clés">
            {level.notions.map((n) => (
              <li
                key={n}
                className="rounded-full border border-zinc-300 px-2 py-0.5 text-zinc-600 dark:border-zinc-700 dark:text-zinc-400"
              >
                {n}
              </li>
            ))}
          </ul>
        )}
        {level.status === "planning" && (
          <p className="text-sm text-zinc-500" role="status">
            ✨ L&apos;IA prépare le plan de ce niveau…
          </p>
        )}
        {level.status === "failed" && (
          <p className="text-sm text-red-600">
            ⚠️ La préparation de ce niveau a échoué
            {role === "owner" && level.error ? ` : ${level.error}` : "."}
          </p>
        )}
        {level.status === "ready" && (
          <div className="grid gap-1 text-sm text-zinc-500">
            <p>
              {level.lessons_completed}/{level.lessons_total} étapes terminées
              {level.generating && ` · ✨ écriture ${level.lessons_generated}/${level.lessons_total}`}
            </p>
            <div className="h-1.5 overflow-hidden rounded-full bg-zinc-200 dark:bg-zinc-800">
              <div
                className={`h-full ${validated ? "bg-emerald-500" : "bg-indigo-600"}`}
                style={{ width: `${pct}%` }}
              />
            </div>
          </div>
        )}
      </Link>
    </li>
  );
}
