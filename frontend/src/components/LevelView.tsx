"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useState } from "react";
import {
  api,
  type CourseLevel,
  type CourseModule,
  DIFFICULTY_LABELS,
  type LessonSummary,
  LEVEL_LABELS,
  type Role,
} from "@/lib/api";
import { canWrite } from "@/lib/coauthors";
import {
  courseBusy,
  findLevel,
  isFurther,
  missingInLevel,
  routeLabel,
  splitBranches,
  splitModules,
  validatedLabel,
} from "@/lib/levels";
import { stepGlyph, stepNodeState, stepStatus } from "@/lib/steps";
import { usePolling, useResource } from "@/lib/useResource";
import { AlreadySeen } from "./AlreadySeen";
import { BranchingPath } from "./BranchingPath";
import { buttonClass } from "./blocks/Feedback";
import { isChapters, PART_LABELS, REVISION_SECTIONS, unitWords } from "@/lib/courseFormat";
import { useCourseNav } from "@/lib/navCourse";
import { ClaudePanel } from "./ClaudePanel";
import { ErrorBox } from "./ErrorBox";
import { type PathNode, PathView } from "./PathView";
import { NotionsMastery } from "./NotionsMastery";
import { StopButton, StoppedNote } from "./StopGeneration";

/** Page d'un niveau : un cours complet (résumé express, modules, examen du niveau). */
export function LevelView() {
  const { id, levelId } = useParams<{ id: string; levelId: string }>();
  const {
    data: course,
    error: loadError,
    reload: load,
    setData,
  } = useResource(useCallback(() => api.getCourse(Number(id)), [id]));
  const [actionError, setError] = useState<string | null>(null);
  usePolling(course !== null && courseBusy(course), load);
  const error = loadError ?? actionError;
  useCourseNav(course);

  if (!course)
    return error ? <ErrorBox message={error} onRetry={load} /> : <p className="text-zinc-500">Chargement…</p>;

  const unit = unitWords(course.format);
  const back = (
    <Link href={`/courses/${course.id}`} className="text-sm text-indigo-600 hover:underline">
      ← {course.title || course.topic}
    </Link>
  );
  const found = findLevel(course.levels, Number(levelId));
  if (!found) {
    return (
      <div className="grid gap-3">
        {back}
        {course.status === "planning" ? (
          <p className="text-zinc-500">✨ L&apos;IA prépare les {unit.many} du cours…</p>
        ) : (
          <ErrorBox message={`${unit.One} introuvable dans ce cours.`} />
        )}
      </div>
    );
  }

  const { level, index, total, previous, next, fork } = found;
  const owner = canWrite(course.role);
  const missing = missingInLevel(level);
  const validated = validatedLabel(level);
  const { recap, modules, exam } = splitModules(level);
  const recapLesson = recap?.lessons.find((l) => l.id === level.recap_lesson_id) ?? recap?.lessons[0] ?? null;
  // Cours en chapitres : l'essentiel fait avancer, les détails sont facultatifs. Un chapitre
  // écrit avant la fusion des formes (avec un résumé express) garde son chemin habituel.
  const revision = isChapters(course.format) && !recapLesson;
  const recapNote = recapLesson ? stepStatus(recapLesson, course.role).note : null;
  const examLesson = exam?.lessons[0] ?? null;
  const pct = level.lessons_total ? Math.round((level.lessons_generated / level.lessons_total) * 100) : 0;

  const generate = async () => {
    setError(null);
    try {
      setData(await api.generateLevel(course.id, level.id));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  const refreshError = loadError && (
    <ErrorBox message={`Impossible de mettre à jour la page : ${loadError}`} onRetry={load} />
  );

  return (
    <>
      <header className="grid gap-2">
        <nav aria-label="Fil d'Ariane" className="text-sm">
          {back}
        </nav>
        <p className="flex flex-wrap items-center gap-2 text-sm text-zinc-500">
          <span className="font-semibold">
            {unit.One} {index + 1} sur {total}
          </span>
          {!!level.path?.length && <span className="tag">🔀 {routeLabel(level.path)}</span>}
          <span className="rounded-full bg-zinc-100 px-2 py-0.5 text-xs text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300">
            {level.part ? PART_LABELS[level.part] : LEVEL_LABELS[level.level]}
          </span>
          {validated && (
            <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-xs font-medium text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300">
              {validated}
            </span>
          )}
          {level.status === "ready" && (
            <span>
              · {level.lessons_completed}/{level.lessons_total} étapes terminées
            </span>
          )}
        </p>
        <h1 className="text-4xl leading-tight font-bold">{level.title}</h1>
        {level.description && <p className="text-zinc-600 dark:text-zinc-400">{level.description}</p>}
        {level.notions.length > 0 && (
          <div className="card max-w-md !p-4">
            <NotionsMastery level={level} />
          </div>
        )}
        <div className="mt-2 flex flex-wrap items-center gap-3">
          {course.role !== "visitor" && level.status === "ready" && (
            <Link href={`/courses/${course.id}/reviser?niveau=${level.id}`} className="btn btn-rust">
              🎓 Réviser {unit.this} avec l&apos;assistant
            </Link>
          )}
          {level.next_lesson_id && !level.validated && (
            <Link
              href={`/lessons/${level.next_lesson_id}`}
              className={
                course.role !== "visitor" && level.status === "ready" ? "btn btn-ghost" : "btn btn-rust"
              }
            >
              {level.lessons_completed ? "Reprendre le parcours" : "Suivre le parcours"}
            </Link>
          )}
          {owner && level.status === "ready" && missing > 0 && !course.claude_app && (
            <button
              type="button"
              onClick={generate}
              disabled={level.generating || course.generating}
              className="btn btn-ghost"
            >
              Générer tout {unit.this}
            </button>
          )}
        </div>
        {level.generating && !course.claude_app && (
          <div className="grid gap-1 text-sm" role="status">
            <p>
              ✨ Génération du {unit.one} : {level.lessons_generated}/{level.lessons_total} étapes écrites
            </p>
            <div className="h-1.5 overflow-hidden rounded-full bg-zinc-200 dark:bg-zinc-800">
              <div className="h-full bg-indigo-600 transition-all" style={{ width: `${pct}%` }} />
            </div>
          </div>
        )}
        {level.generating && level.status === "ready" && owner && !course.claude_app && (
          <StopButton courseId={course.id} onStopped={setData} />
        )}
        {course.stopped &&
          !course.generating &&
          !level.generating &&
          (missing > 0 || level.status !== "ready") && <StoppedNote text={course.stopped} />}
        {actionError && <ErrorBox message={actionError} />}
        {refreshError}
      </header>

      {owner && course.claude_app && (level.status !== "ready" || missing > 0) && (
        <ClaudePanel
          course={course}
          onChange={load}
          onProgress={load}
          ask={`écris le niveau « ${level.title} » (niveau_id ${level.id}). Demande-moi d'abord combien de leçons je veux.`}
        />
      )}

      {level.status === "todo" && !(owner && course.claude_app) && (
        <div className="card grid gap-2 border-dashed p-6 text-center">
          <p className="text-lg">
            {isFurther(level)
              ? "Pour aller plus loin : ce chapitre sort du cours et reste facultatif."
              : `Le plan de ${unit.this} n'est pas encore écrit.`}
          </p>
          {owner ? (
            <>
              <p className="text-sm text-zinc-500">
                L&apos;IA écrit son plan{isChapters(course.format) ? "" : " et ses leçons"} quand tu le
                demandes.
              </p>
              <button
                type="button"
                className={`${buttonClass} mx-auto w-fit`}
                onClick={generate}
                disabled={course.generating}
              >
                Préparer {unit.this}
              </button>
            </>
          ) : (
            <p className="text-sm text-zinc-500">L&apos;auteur du cours ne l&apos;a pas encore préparé.</p>
          )}
        </div>
      )}

      {level.status === "planning" && !(owner && course.claude_app) && (
        <div role="status" className="card grid gap-2 border-dashed p-6 text-center">
          <p className="text-lg">✨ L&apos;IA prépare le plan de {unit.this}…</p>
          <p className="text-sm text-zinc-500">
            Ça prend en général une à deux minutes. Tu peux quitter la page, ça continue sans toi.
          </p>
          {owner && (
            <StopButton
              courseId={course.id}
              onStopped={setData}
              hint="Le plan en cours sera abandonné ; ce qui est déjà écrit reste."
              className="justify-center"
            />
          )}
        </div>
      )}

      {level.status === "failed" && (
        <div className="grid gap-3">
          <ErrorBox
            message={`La préparation de ${unit.this} a échoué${owner ? ` : ${level.error ?? "erreur inconnue"}` : "."}`}
          />
          {owner && (
            <button
              type="button"
              className={`${buttonClass} w-fit`}
              onClick={generate}
              disabled={course.generating}
            >
              Relancer
            </button>
          )}
        </div>
      )}

      {level.status === "ready" && (
        <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_320px]">
          <section aria-labelledby="etapes">
            <h2 id="etapes" className="sr-only">
              Les étapes du {unit.one}
            </h2>
            {revision ? (
              <RevisionPath level={level} role={course.role} courseId={course.id} />
            ) : (
              <LevelPath level={level} role={course.role} />
            )}
          </section>
          <aside className="grid content-start gap-4" aria-label={`Valider ${unit.this}`}>
            {revision ? (
              <section aria-labelledby="revision-chapitre" className="card grid gap-2">
                <p className="eyebrow">🎯 Chapitre</p>
                <h2 id="revision-chapitre" className="text-xl font-bold">
                  L&apos;essentiel d&apos;abord
                </h2>
                <p className="text-sm">
                  Réussis les tests de l&apos;essentiel (70 %) : le chapitre est revu et le suivant
                  s&apos;ouvre. L&apos;examen et les détails sont facultatifs et ne bloquent rien. Tu connais
                  déjà une partie ? Lève l&apos;ordre imposé sur la page du cours.
                </p>
              </section>
            ) : (
              <section aria-labelledby="resume-express" className="card grid gap-2">
                <p className="eyebrow">⚡ Raccourci</p>
                <h2 id="resume-express" className="text-xl font-bold">
                  Résumé express
                </h2>
                {level.already_seen && <AlreadySeen />}
                <p className="text-sm">
                  Tu connais déjà {unit.this} ? Le résumé express le reprend en accéléré, avec une fiche de
                  rappel à la fin, puis tu passes directement l&apos;examen : réussi (70 %), il valide{" "}
                  {`le ${unit.one}`}.
                </p>
                {recapLesson ? (
                  <>
                    <Link href={`/lessons/${recapLesson.id}`} className="btn btn-ghost btn-sm w-fit">
                      {recapLesson.completed ? "Revoir le résumé express" : "Faire le résumé express"}
                    </Link>
                    {recapNote && <span className="text-sm text-zinc-500 italic">{recapNote}</span>}
                  </>
                ) : (
                  <p className="text-sm text-zinc-500">Pas encore de résumé express pour {unit.this}.</p>
                )}
              </section>
            )}
            {exam && (
              <section aria-labelledby="examen-niveau" className="card grid gap-1">
                <h2 id="examen-niveau" className="font-sans text-base font-bold">
                  🎓 Examen du {unit.one}
                </h2>
                <p className="text-sm text-zinc-500">
                  {revision ? (
                    "Facultatif : pour vérifier l'essentiel d'un coup. Il s'ouvre une fois l'essentiel revu."
                  ) : (
                    <>
                      Réussi, il valide {`le ${unit.one}`}. Il s&apos;ouvre quand le tronc commun et une
                      branche (s&apos;il y en a) sont faits ; pour sauter des parties, lis au moins le résumé
                      express.
                    </>
                  )}
                </p>
                {examLesson && !examLesson.locked && !examLesson.completed && (
                  <Link href={`/lessons/${examLesson.id}`} className="btn btn-ghost btn-sm mt-1 w-fit">
                    Passer l&apos;examen
                  </Link>
                )}
              </section>
            )}
            {modules.some((m) => m.objectives.length > 0) && (
              <details className="card text-sm">
                <summary className="cursor-pointer font-bold">Objectifs des modules</summary>
                <ol className="mt-2 grid gap-2">
                  {modules.map((m, mi) => (
                    <li key={m.id}>
                      <p className="font-semibold">
                        {mi + 1}. {m.title}
                        {m.difficulty && m.difficulty !== "moyen" && (
                          <span className="ml-2 text-xs font-normal text-zinc-500">
                            {DIFFICULTY_LABELS[m.difficulty]}
                          </span>
                        )}
                      </p>
                      <ul className="list-disc pl-5 text-zinc-600 dark:text-zinc-400">
                        {m.objectives.map((o) => (
                          <li key={o}>{o}</li>
                        ))}
                      </ul>
                    </li>
                  ))}
                </ol>
              </details>
            )}
          </aside>
        </div>
      )}

      <nav
        aria-label={`Autres ${unit.many}`}
        className="flex flex-wrap items-center gap-4 border-t border-zinc-200 pt-4 text-sm dark:border-zinc-800"
      >
        {previous && (
          <Link
            href={`/courses/${course.id}/niveaux/${previous.id}`}
            className="text-indigo-600 hover:underline"
          >
            ← {unit.One} précédent : {previous.title}
          </Link>
        )}
        {next && (
          <Link
            href={`/courses/${course.id}/niveaux/${next.id}`}
            className="ml-auto text-indigo-600 hover:underline"
          >
            {unit.One} suivant : {next.title} →
          </Link>
        )}
        {fork && (
          <Link href={`/courses/${course.id}#chemins`} className="ml-auto text-indigo-600 hover:underline">
            Ensuite : choisis ton chemin →
          </Link>
        )}
      </nav>
    </>
  );
}

const STEP_HEADINGS = { recap: "Résumé express", exam: "Examen du niveau" } as const;

type Group = { heading?: string; lessons: LessonSummary[]; action?: PathNode["headingAction"] };

/** Nœuds du chemin pour des groupes d'étapes ; `first` : numéro de la leçon précédente. */
function pathNodes(groups: Group[], level: CourseLevel, role: Role, first = 0): PathNode[] {
  let number = first;
  return groups.flatMap((g) =>
    g.lessons.map((l, i) => {
      if (l.kind === "lesson") number += 1;
      const state = stepNodeState(l, level.next_lesson_id);
      const { note } = stepStatus(l, role);
      return {
        key: l.id,
        state,
        glyph: stepGlyph(l, state, number),
        href: l.locked ? undefined : `/lessons/${l.id}`,
        shape: l.kind === "recap" ? "chest" : l.kind === "lesson" ? "round" : "test",
        heading: i === 0 ? g.heading : undefined,
        headingAction: i === 0 ? g.action : undefined,
        ariaLabel: l.title,
        label: l.title,
        detail: note ?? l.summary,
      } satisfies PathNode;
    }),
  );
}

function lessonCount(modules: CourseModule[]): number {
  return modules.reduce((n, m) => n + m.lessons.filter((l) => l.kind === "lesson").length, 0);
}

/**
 * Chemin du niveau (M05) : résumé express et tronc commun, d'où partent les
 * branches (une seule suffit), qui se rejoignent à l'examen du niveau.
 */
function LevelPath({ level, role }: { level: CourseLevel; role: Role }) {
  const { recap, modules, exam } = splitModules(level);
  const { trunk, branches } = splitBranches(modules);
  const head: Group[] = [
    ...(recap ? [{ heading: STEP_HEADINGS.recap, lessons: recap.lessons }] : []),
    ...trunk.map((m, i) => ({ heading: `${i + 1}. ${m.title}`, lessons: m.lessons })),
  ];
  const tail: Group[] = exam ? [{ heading: exam.title || STEP_HEADINGS.exam, lessons: exam.lessons }] : [];
  if (branches.length === 0)
    return <PathView nodes={pathNodes([...head, ...tail], level, role)} label="Étapes du niveau" />;
  const trunkLessons = lessonCount(trunk);
  return (
    <div className="grid gap-3">
      <BranchingPath
        head={pathNodes(head, level, role)}
        branches={branches.map((b) => {
          const lessons = b.modules.flatMap((m) => m.lessons);
          return {
            key: b.name,
            name: b.name,
            nodes: pathNodes(
              b.modules.map((m, i) => ({
                // Le nom de la branche est déjà posé juste au-dessus.
                heading: i === 0 && m.title === b.name ? undefined : m.title,
                lessons: m.lessons,
              })),
              level,
              role,
              trunkLessons,
            ),
            started: lessons.some((l) => l.completed),
            chosen: level.chosen_branch === b.name,
            tag: level.chosen_branch === b.name ? "ta branche" : undefined,
            summary: `${lessons.length} étapes`,
          };
        })}
        tail={pathNodes(tail, level, role)}
        label="Tronc commun"
      />
      <p className="text-sm text-zinc-500">
        Le tronc donne les bases ; une seule branche suffit avant l&apos;examen, et rien n&apos;empêche de
        suivre les autres.
      </p>
    </div>
  );
}

/**
 * Chemin d'un chapitre de révision : l'essentiel (qui fait avancer), l'examen facultatif,
 * puis les détails, facultatifs et jamais bloquants.
 */
function RevisionPath({ level, role, courseId }: { level: CourseLevel; role: Role; courseId: number }) {
  const { modules, exam } = splitModules(level);
  const essentials = modules.filter((m) => !m.detail);
  const details = modules.filter((m) => m.detail);
  // Chaque petit chapitre se révise aussi seul avec l'assistant.
  const group = (m: CourseModule): Group => ({
    heading: m.title,
    lessons: m.lessons,
    action:
      role !== "visitor" && m.lessons.some((l) => l.kind === "lesson")
        ? { href: `/courses/${courseId}/reviser?niveau=${level.id}&partie=${m.id}`, label: "🎓 Réviser" }
        : undefined,
  });
  const head: Group[] = [
    ...essentials.map(group),
    ...(exam ? [{ heading: `${exam.title || STEP_HEADINGS.exam} (facultatif)`, lessons: exam.lessons }] : []),
  ];
  return (
    <div className="grid gap-6">
      <section aria-label={REVISION_SECTIONS.essentiel} className="grid gap-2">
        <p className="eyebrow">{REVISION_SECTIONS.essentiel}</p>
        <PathView nodes={pathNodes(head, level, role)} label={REVISION_SECTIONS.essentiel} />
      </section>
      {details.length > 0 && (
        <section aria-label={REVISION_SECTIONS.details} className="grid gap-2">
          <p className="eyebrow">{REVISION_SECTIONS.details}</p>
          <p className="note-hand">Pour aller plus loin, à ton rythme : rien ici ne bloque la suite.</p>
          <PathView
            nodes={pathNodes(details.map(group), level, role, lessonCount(essentials))}
            label={REVISION_SECTIONS.details}
          />
        </section>
      )}
    </div>
  );
}
