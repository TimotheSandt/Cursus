"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import { api, type CourseSummary, levelRange } from "@/lib/api";
import { isChapters } from "@/lib/courseFormat";
import { homeCourses, homeStats, resumeCourse } from "@/lib/home";
import { usePolling, useResource } from "@/lib/useResource";
import { routeLabel } from "@/lib/levels";
import { useAuth } from "./AuthProvider";
import { PendingShares } from "./AIShares";
import { AuthorInvitations } from "./AuthorInvitations";
import { CourseRow } from "./CourseRow";
import { ErrorBox } from "./ErrorBox";
import { PendingFriendRequests } from "./FriendRequests";
import { KnowledgeMapView } from "./KnowledgeMapView";
import { LastBadge, PlayerCard, TodayCard } from "./LearningCards";
import { MiniLeaderboard } from "./Leaderboard";
import { PendingOffers } from "./OfferCard";
import { QuestList } from "./RewardPanel";
import { PendingInvites } from "./RoomInvites";

/** Accueil (maquette M02) : reprendre où on en était, sa progression et ses cours. */
export function HomeView() {
  const { user } = useAuth();
  const {
    data: courses,
    error: loadError,
    reload: load,
  } = useResource(useCallback(() => api.listCourses(), []));
  const { data: learning } = useResource(useCallback(() => api.getBadges(), []));
  usePolling(Boolean(courses?.some((c) => c.status === "planning" || c.generating)), load, 4000);
  // Une demande acceptée ici fait relire le petit classement.
  const [answered, setAnswered] = useState(0);
  const resume = courses ? resumeCourse(courses) : null;
  const today = new Intl.DateTimeFormat("fr-FR", { weekday: "long", day: "numeric", month: "long" }).format(
    new Date(),
  );

  return (
    <>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="grid gap-2">
          <p className="eyebrow">{today}</p>
          <h1 className="text-4xl font-bold sm:text-5xl">Bon retour, {user?.username ?? "explorateur"}</h1>
        </div>
      </div>

      {loadError && <ErrorBox message={loadError} onRetry={load} />}
      {courses === null && !loadError && <p className="text-zinc-500">Chargement…</p>}

      <PendingInvites />
      <AuthorInvitations />
      <PendingFriendRequests onAnswered={() => setAnswered((n) => n + 1)} />
      <PendingShares />
      <PendingOffers onAccepted={load} />

      {courses && (
        // Deux colonnes sur grand écran : le travail du jour et les cours à gauche, le niveau du
        // compte et les raccourcis à droite, collés en haut si l'écran est assez haut pour les voir
        // en entier. Sur téléphone, les colonnes s'effacent (`contents`) et `order` remet tout
        // dans l'ordre de lecture.
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px] lg:items-start">
          <div className="grid min-w-0 content-start gap-8 max-lg:contents">
            {resume && (
              <div className="max-lg:order-1">
                <ResumeCard course={resume} />
              </div>
            )}
            {courses.length > 0 && learning && (
              <div className="max-lg:order-2">
                <TodayCard data={learning} />
              </div>
            )}
            <MyCourses courses={courses} skip={resume} />
            {courses.length > 0 && (
              <section className="grid gap-4 max-lg:order-5" aria-label="Carte du savoir">
                <KnowledgeMapView compact />
              </section>
            )}
          </div>
          <aside
            className="grid content-start gap-6 max-lg:contents lg:[@media(min-height:56rem)]:sticky lg:top-6"
            aria-label="Mon avancée"
          >
            {learning && courses.length > 0 && (
              <div className="card grid gap-5 max-lg:order-3">
                <PlayerCard data={learning} />
                <QuestList quests={learning.quests} />
                <div className="border-t border-zinc-200 pt-4 dark:border-zinc-800">
                  <LastBadge data={learning} />
                </div>
              </div>
            )}
            <MiniLeaderboard key={answered} className="max-lg:order-6" />
            <Shortcuts />
          </aside>
        </div>
      )}
    </>
  );
}

/** « Mes cours » : quelques cours (pas celui de « Reprendre », déjà en haut), lien vers tous. */
function MyCourses({ courses, skip }: { courses: CourseSummary[]; skip: CourseSummary | null }) {
  const stats = homeStats(courses);
  const shown = homeCourses(courses, 4, skip?.id);
  // « Parcours » ne liste que les parcours, « Révisions » que les cours et examens.
  const paths = courses.filter((c) => !isChapters(c.format)).length;
  return (
    <section className="grid content-start gap-4 max-lg:order-4" aria-labelledby="mes-cours">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h2 id="mes-cours" className="text-2xl font-bold">
          Mes cours
        </h2>
        {stats.courses > 0 && (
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
        <>
          {shown.length === 0 && (
            <p className="text-sm text-zinc-500">
              Ton seul cours est juste au-dessus, dans « Reprendre ». Un autre sujet te tente ?
            </p>
          )}
          {shown.length > 0 && (
            <ul className="grid gap-3 md:grid-cols-2">
              {shown.map((c) => (
                <CourseRow key={c.id} course={c} compact />
              ))}
            </ul>
          )}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="flex flex-wrap gap-x-4 gap-y-1 text-sm font-semibold">
              {paths > 0 && (
                <Link href="/parcours" className="text-indigo-600 dark:text-indigo-300">
                  Tous mes parcours ({paths}) →
                </Link>
              )}
              {courses.length > paths && (
                <Link href="/revisions" className="text-indigo-600 dark:text-indigo-300">
                  Tous mes cours et examens ({courses.length - paths}) →
                </Link>
              )}
            </p>
            <Link href="/nouveau" className="btn btn-ghost btn-sm">
              + Nouveau cours
            </Link>
          </div>
        </>
      )}
    </section>
  );
}

/** Raccourcis vers le reste du site : un lien par ligne plutôt qu'une carte par sujet. */
function Shortcuts() {
  const links = [
    { href: "/culture", icon: "🧠", title: "Culture G", text: "Le défi du jour : 10 questions" },
    { href: "/salons", icon: "⚔️", title: "Salons", text: "Un quiz en direct entre amis" },
    { href: "/amis", icon: "👥", title: "Amis", text: "Tes amis et les classements" },
    { href: "/catalogue", icon: "🧭", title: "Catalogue", text: "Les cours publics des autres" },
    { href: "/assistant", icon: "💬", title: "Assistant", text: "Une question ? Il connaît tes cours" },
  ];
  return (
    <nav className="card grid gap-1 p-3 max-lg:order-7" aria-label="Raccourcis">
      {links.map((l) => (
        <Link
          key={l.href}
          href={l.href}
          className="flex items-center gap-3 rounded-xl px-3 py-2.5 hover:bg-zinc-100 dark:hover:bg-zinc-800"
        >
          <span className="text-2xl" aria-hidden>
            {l.icon}
          </span>
          <span className="grid flex-1">
            <span className="font-semibold">{l.title}</span>
            <span className="text-sm text-zinc-500">{l.text}</span>
          </span>
          <span className="text-zinc-400" aria-hidden>
            →
          </span>
        </Link>
      ))}
    </nav>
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
          {course.steps_completed}/{course.steps_total} étapes · {course.levels_validated}/
          {course.levels_total} niveaux validés
          {!!course.chosen_path?.length && ` · chemin « ${routeLabel(course.chosen_path)} »`}
        </span>
      </div>
      <Link
        href={
          course.next_lesson_id && !course.path_choice
            ? `/lessons/${course.next_lesson_id}`
            : `/courses/${course.id}`
        }
        className="btn btn-rust"
      >
        {course.path_choice ? "Choisir mon chemin →" : "Continuer →"}
      </Link>
    </div>
  );
}
