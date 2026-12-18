"use client";

import Link from "next/link";
import { useCallback } from "react";
import { api, type CourseSummary, levelRange } from "@/lib/api";
import { homeStats, resumeCourse } from "@/lib/home";
import { usePolling, useResource } from "@/lib/useResource";
import { ErrorBox } from "./ErrorBox";
import { LearningCards } from "./LearningCards";

/** Accueil (maquette M02) : reprendre où on en était, sa progression et ses cours. */
export function HomeView() {
  const {
    data: courses,
    error: loadError,
    reload: load,
  } = useResource(useCallback(() => api.listCourses(), []));
  usePolling(Boolean(courses?.some((c) => c.status === "planning" || c.generating)), load, 4000);
  const resume = courses ? resumeCourse(courses) : null;
  const stats = courses ? homeStats(courses) : null;
  const today = new Intl.DateTimeFormat("fr-FR", { weekday: "long", day: "numeric", month: "long" }).format(
    new Date(),
  );

  return (
    <>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="grid gap-1">
          <p className="eyebrow">{today}</p>
          <h1 className="text-4xl font-bold">Bon retour, explorateur</h1>
        </div>
        <Link href="/nouveau" className="btn btn-rust">
          + Nouveau cours
        </Link>
      </div>

      {loadError && <ErrorBox message={loadError} onRetry={load} />}
      {courses === null && !loadError && <p className="text-zinc-500">Chargement…</p>}

      {resume && <ResumeCard course={resume} />}

      {courses && courses.length > 0 && <LearningCards />}

      {stats && stats.courses > 0 && (
        <div className="grid gap-4 sm:grid-cols-3">
          <Stat label="Cours suivis" value={stats.courses} detail={`${stats.inProgress} en cours`} />
          <Stat
            label="Étapes terminées"
            value={stats.lessonsCompleted}
            detail={`sur ${stats.lessonsTotal} étapes écrites ou prévues`}
          />
          <Stat
            label="Niveaux validés"
            value={stats.levelsValidated}
            detail={`sur ${stats.levelsTotal} niveaux`}
          />
        </div>
      )}

      {courses && (
        <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_320px]">
          <section className="card grid content-start gap-4" aria-labelledby="mes-cours">
            <h2 id="mes-cours" className="text-2xl font-bold">
              Mes cours
            </h2>
            {courses.length === 0 ? (
              <div className="grid justify-items-start gap-3">
                <p className="reading">
                  Ton carnet est encore vierge. Choisis un sujet : l&apos;IA trace le chemin.
                </p>
                <Link href="/nouveau" className="btn">
                  Créer mon premier cours
                </Link>
              </div>
            ) : (
              <ul className="grid gap-3">
                {courses.map((c) => (
                  <CourseRow key={c.id} course={c} />
                ))}
              </ul>
            )}
          </section>
          <aside className="card grid content-start gap-3" aria-label="Explorer">
            <h2 className="text-xl font-bold">Explorer</h2>
            <p className="text-sm text-zinc-500">
              Les cours publics des autres explorateurs : suis-en un, ou inspire-toi pour créer le tien.
            </p>
            <Link href="/catalogue" className="btn btn-ghost btn-sm w-fit">
              Ouvrir le catalogue
            </Link>
            <Link href="/carte" className="text-sm font-semibold text-indigo-600">
              Ouvrir la carte du savoir
            </Link>
            <p className="note-hand">Une question en passant ? L&apos;assistant connaît tes cours.</p>
            <Link href="/assistant" className="text-sm font-semibold text-indigo-600">
              Parler à l&apos;assistant
            </Link>
          </aside>
        </div>
      )}
    </>
  );
}

function Stat({ label, value, detail }: { label: string; value: number; detail: string }) {
  return (
    <div className="card grid gap-1">
      <h2 className="font-sans text-sm font-bold text-zinc-600 dark:text-zinc-400">{label}</h2>
      <p className="font-display text-3xl font-bold text-indigo-600 dark:text-indigo-300">{value}</p>
      <p className="text-sm text-zinc-500">{detail}</p>
    </div>
  );
}

/** Carte « Reprendre » : un aperçu du chemin et la prochaine étape. */
function ResumeCard({ course }: { course: CourseSummary }) {
  const done = Math.min(course.levels_validated, 2);
  return (
    <div className="card flex flex-wrap items-center gap-6 px-6 py-5">
      <div className="flex items-center gap-3" aria-hidden>
        {Array.from({ length: done }, (_, i) => (
          <span key={i} className="flex items-center gap-3">
            <span className="node node-done !h-11 !w-11">✓</span>
            <span className="h-[3px] w-6 bg-indigo-600" />
          </span>
        ))}
        <span className="node node-now">▶</span>
        <span className="w-6 border-t-[3px] border-dashed border-zinc-400" />
        <span className="node node-lock !h-11 !w-11">?</span>
      </div>
      <div className="grid min-w-0 flex-1 gap-1">
        <span className="text-sm font-semibold text-zinc-500">
          {course.lessons_completed ? "Reprendre" : "Commencer"} ·{" "}
          {levelRange(course.level, course.level_end)}
        </span>
        <strong className="font-display text-2xl text-indigo-600 dark:text-indigo-300">{course.title}</strong>
        <span className="text-sm text-zinc-500">
          {course.lessons_completed}/{course.lessons_total} étapes · {course.levels_validated}/
          {course.levels_total} niveaux validés
        </span>
      </div>
      <Link
        href={course.next_lesson_id ? `/lessons/${course.next_lesson_id}` : `/courses/${course.id}`}
        className="btn"
      >
        Continuer
      </Link>
    </div>
  );
}

function CourseRow({ course: c }: { course: CourseSummary }) {
  const pct = c.lessons_total ? Math.round((c.lessons_completed / c.lessons_total) * 100) : 0;
  const status =
    c.status === "planning"
      ? "✨ l'IA prépare le plan…"
      : c.status === "failed"
        ? "⚠️ création échouée"
        : c.generating
          ? `✨ génération ${c.lessons_generated}/${c.lessons_total}`
          : `${c.lessons_completed}/${c.lessons_total} étapes`;
  return (
    <li className="flex flex-wrap items-center gap-x-4 gap-y-1">
      <span className="tag">{levelRange(c.level, c.level_end)}</span>
      <Link href={`/courses/${c.id}`} className="min-w-40 flex-1 font-bold">
        {c.title}
        {c.visibility === "public" && <span className="tag tag-teal ml-2">public</span>}
        {c.role === "reader" && <span className="tag ml-2">partagé avec toi</span>}
      </Link>
      <div className="bar w-40" aria-hidden>
        <span style={{ width: `${pct}%` }} />
      </div>
      <span className="w-36 text-sm text-zinc-500">{status}</span>
    </li>
  );
}
