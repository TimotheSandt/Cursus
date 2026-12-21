"use client";

import Link from "next/link";
import { useCallback } from "react";
import { api, type CourseSummary, levelRange } from "@/lib/api";
import { isChapters } from "@/lib/courseFormat";
import { homeStats, resumeCourse } from "@/lib/home";
import { usePolling, useResource } from "@/lib/useResource";
import { ErrorBox } from "./ErrorBox";
import { LastBadge, PlayerCard, TodayCard } from "./LearningCards";
import { PendingOffers } from "./OfferCard";
import { QuestList } from "./RewardPanel";

/** Accueil (maquette M02) : reprendre où on en était, sa progression et ses cours. */
export function HomeView() {
  const {
    data: courses,
    error: loadError,
    reload: load,
  } = useResource(useCallback(() => api.listCourses(), []));
  const { data: learning } = useResource(useCallback(() => api.getBadges(), []));
  usePolling(Boolean(courses?.some((c) => c.status === "planning" || c.generating)), load, 4000);
  const resume = courses ? resumeCourse(courses) : null;
  const stats = courses ? homeStats(courses) : null;
  const today = new Intl.DateTimeFormat("fr-FR", { weekday: "long", day: "numeric", month: "long" }).format(
    new Date(),
  );

  return (
    <>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="grid gap-2">
          <p className="eyebrow">{today}</p>
          <h1 className="text-4xl font-bold sm:text-5xl">Bon retour, explorateur</h1>
        </div>
      </div>

      {loadError && <ErrorBox message={loadError} onRetry={load} />}
      {courses === null && !loadError && <p className="text-zinc-500">Chargement…</p>}

      <PendingOffers onAccepted={load} />

      {resume && <ResumeCard course={resume} />}

      {courses && courses.length > 0 && learning && <TodayCard data={learning} />}

      {courses && (
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
          <section className="grid content-start gap-5" aria-labelledby="mes-cours">
            <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
              <h2 id="mes-cours" className="text-2xl font-bold">
                Mes cours
              </h2>
              {stats && stats.courses > 0 && (
                <p className="text-sm text-zinc-500">
                  {stats.courses} cours
                  {stats.lessonsTotal > 0 && (
                    <>
                      {" "}
                      · {stats.lessonsCompleted}/{stats.lessonsTotal} étapes · {stats.levelsValidated}/
                      {stats.levelsTotal} niveau{stats.levelsTotal > 1 ? "x" : ""} validé
                      {stats.levelsValidated > 1 ? "s" : ""}
                    </>
                  )}
                </p>
              )}
            </div>
            {courses.length === 0 ? (
              <div className="card grid justify-items-start gap-4">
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
                <li>
                  <Link
                    href="/nouveau"
                    className="flex items-center justify-center gap-2 rounded-[18px] border-2 border-dashed border-zinc-300 px-6 py-5 font-bold text-zinc-500 hover:border-red-400 dark:border-zinc-700"
                  >
                    + Nouveau cours
                  </Link>
                </li>
              </ul>
            )}
          </section>
          <aside className="grid content-start gap-6" aria-label="Explorer">
            {learning && courses.length > 0 && (
              <div className="card grid gap-5">
                <PlayerCard data={learning} />
                <QuestList quests={learning.quests} />
              </div>
            )}
            {learning && courses.length > 0 && (
              <div className="card">
                <LastBadge data={learning} />
              </div>
            )}
            <div className="card grid content-start gap-3">
              <h2 className="text-xl font-bold">🧠 Culture G</h2>
              <p className="text-sm text-zinc-500">
                Le défi du jour : 10 questions, une explication après chaque réponse.
              </p>
              <Link href="/culture" className="btn btn-ghost btn-sm w-fit">
                Jouer
              </Link>
            </div>
            <div className="card grid content-start gap-3">
              <h2 className="text-xl font-bold">Explorer</h2>
              <p className="text-sm text-zinc-500">
                Les cours publics des autres explorateurs : suis-en un, ou inspire-toi pour créer le tien.
              </p>
              <Link href="/catalogue" className="btn btn-ghost btn-sm w-fit">
                Ouvrir le catalogue
              </Link>
              <Link href="/carte" className="text-sm font-semibold text-indigo-600 dark:text-indigo-300">
                Ouvrir la carte du savoir →
              </Link>
              <p className="note-hand mt-2">Une question en passant ? L&apos;assistant connaît tes cours.</p>
              <Link href="/assistant" className="text-sm font-semibold text-indigo-600 dark:text-indigo-300">
                Parler à l&apos;assistant →
              </Link>
            </div>
          </aside>
        </div>
      )}
    </>
  );
}

/** Carte « Reprendre » : un aperçu du chemin et la prochaine étape. */
function ResumeCard({ course }: { course: CourseSummary }) {
  const done = Math.min(course.levels_validated, 2);
  return (
    <div className="card flex flex-wrap items-center gap-x-8 gap-y-5 px-7 py-7">
      <div className="hidden items-center gap-3 sm:flex" aria-hidden>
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
      <div className="grid min-w-56 flex-1 gap-1.5">
        <span className="eyebrow">
          {course.lessons_completed ? "Reprendre" : "Commencer"} ·{" "}
          {levelRange(course.level, course.level_end)}
        </span>
        <strong className="font-display text-3xl text-indigo-600 dark:text-indigo-300">{course.title}</strong>
        <span className="text-sm text-zinc-500">
          {course.lessons_completed}/{course.lessons_total} étapes · {course.levels_validated}/
          {course.levels_total} niveaux validés
        </span>
      </div>
      <Link
        href={course.next_lesson_id ? `/lessons/${course.next_lesson_id}` : `/courses/${course.id}`}
        className="btn btn-rust"
      >
        Continuer →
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
          : isChapters(c.format)
            ? `${c.lessons_total} points à réviser`
            : `${c.lessons_completed}/${c.lessons_total} étapes`;
  const chapters = isChapters(c.format);
  return (
    <li>
      <Link
        href={`/courses/${c.id}`}
        className="card flex flex-wrap items-center gap-x-6 gap-y-3 transition-colors hover:border-zinc-400"
      >
        <span className="grid min-w-48 flex-1 gap-1.5">
          <span className="flex flex-wrap items-center gap-2">
            <span className="tag">{chapters ? "Cours" : levelRange(c.level, c.level_end)}</span>
            {c.visibility === "public" && <span className="tag tag-teal">public</span>}
            {c.role === "reader" && <span className="tag">partagé avec toi</span>}
          </span>
          <span className="font-display text-xl font-bold text-indigo-600 dark:text-indigo-300">
            {c.title}
          </span>
        </span>
        <span className="grid w-full gap-1.5 sm:w-48">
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
