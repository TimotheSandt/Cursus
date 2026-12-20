"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useState } from "react";
import { api, LEVEL_LABELS, levelRange } from "@/lib/api";
import { canReorient } from "@/lib/publish";
import { countUnits, isChapters, partHeading, unitWords } from "@/lib/courseFormat";
import {
  courseBusy,
  currentLevel,
  isFurther,
  levelNodeState,
  levelsProgress,
  validatedLabel,
} from "@/lib/levels";
import { usePolling, useResource } from "@/lib/useResource";
import { AddChapterForm } from "./AddChapterForm";
import { buttonClass } from "./blocks/Feedback";
import { CourseSources } from "./CourseSources";
import { ErrorBox } from "./ErrorBox";
import { PaperCard } from "./PaperCard";
import { type PathNode, PathView } from "./PathView";
import { MapPlacement } from "./MapPlacement";
import { ReorientPanel } from "./ReorientPanel";
import { SharePanel } from "./SharePanel";
import { NotionsMastery } from "./NotionsMastery";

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

  // Plan raté après une réorientation : l'ancien contenu (et la progression) est encore là, et
  // le nouveau plan va le remplacer.
  const replan = () => {
    const done = course.lessons_completed;
    if (
      done > 0 &&
      !window.confirm(
        `Refaire le plan remplacera les leçons actuelles : ta progression (${done} étape${done > 1 ? "s" : ""}) et celle des personnes avec qui tu l'as partagé seront perdues.`,
      )
    )
      return;
    void generateAll();
  };

  const owner = course.role === "owner";
  const unit = unitWords(course.format);
  const chapters = isChapters(course.format);
  const revision = course.format === "revision";
  // Un cours en chapitres : un seul niveau ; un parcours : la plage de niveaux.
  const levelsText = revision
    ? `Révision d'examen · ${LEVEL_LABELS[course.level]}`
    : chapters
      ? `Cours · ${LEVEL_LABELS[course.level]}`
      : levelRange(course.level, course.level_end);
  // Révision : l'élève peut lever l'ordre imposé (il connaît déjà certaines parties).
  const toggleUnlock = async (unlocked: boolean) => {
    try {
      setData(await api.setUnlocked(course.id, unlocked));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };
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
      <div className="card grid gap-2 border-dashed p-6 text-center">
        <p className="text-sm text-zinc-500">{levelsText}</p>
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
          <button type="button" className={`${buttonClass} w-fit`} onClick={replan}>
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

  const nodes: PathNode[] = course.levels.map((level, i) => {
    const state = levelNodeState(level, current);
    const validated = validatedLabel(level);
    return {
      key: level.id,
      state,
      glyph: state === "done" ? "✓" : state === "now" ? "▶" : isFurther(level) ? "✦" : String(i + 1),
      href: `/courses/${course.id}/niveaux/${level.id}`,
      heading: partHeading(course.levels, i),
      ariaLabel: `${unit.One} ${i + 1} : ${level.title}`,
      label: level.title,
      detail:
        level.status === "planning"
          ? `✨ l'IA prépare ${unit.this}…`
          : level.status === "todo"
            ? "Facultatif · préparé quand tu l'ouvres"
            : level.status === "failed"
              ? "⚠️ préparation échouée"
              : `${chapters ? `${unit.One} ${i + 1}` : LEVEL_LABELS[level.level]} · ${validated ?? `${level.lessons_completed}/${level.lessons_total} étapes`}${
                  level.generating ? ` · ✨ écriture ${level.lessons_generated}/${level.lessons_total}` : ""
                }`,
    };
  });
  const coursePct = course.lessons_total
    ? Math.round((course.lessons_completed / course.lessons_total) * 100)
    : 0;

  return (
    <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_320px]">
      <div className="grid content-start gap-6">
        <header className="grid gap-2">
          <p className="eyebrow">
            {levelsText}
            {course.visibility === "public" && " · public"}
            {course.role === "reader" && " · partagé avec toi"}
          </p>
          <h1 className="text-4xl leading-tight font-bold">{course.title}</h1>
          <p className="reading text-zinc-600 dark:text-zinc-400">{course.description}</p>
          <div className="mt-2 flex flex-wrap items-center gap-3">
            {course.next_lesson_id && (
              <Link href={`/lessons/${course.next_lesson_id}`} className="btn btn-rust">
                {course.lessons_completed ? "Reprendre" : "Commencer"}
              </Link>
            )}
            {revision && course.role !== "visitor" && course.levels.length > 0 && (
              <Link href={`/courses/${course.id}/reviser`} className="btn btn-ghost">
                🎓 Réviser avec l&apos;assistant
              </Link>
            )}
            {course.role === "visitor" && (
              <button type="button" onClick={followCourse} className="btn btn-ghost">
                Ajouter à mes cours
              </button>
            )}
            {owner && (missing > 0 || failedLevels) && !course.generating && (
              <button type="button" onClick={generateAll} className="btn btn-ghost">
                {course.error ? "Reprendre la génération" : "Tout générer"}
              </button>
            )}
          </div>
          {revision && course.role !== "visitor" && (
            <label className="flex w-fit items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={course.unlocked ?? false}
                onChange={(e) => void toggleUnlock(e.target.checked)}
                className="accent-indigo-600"
              />
              Lever l&apos;ordre imposé : je connais déjà certaines parties, tout est ouvert
            </label>
          )}
          {course.generating && (
            <div className="grid gap-1 text-sm" role="status">
              <p>
                ✨ Génération du cours : {course.lessons_generated}/{course.lessons_total} étapes écrites
              </p>
              <div className="bar">
                <span style={{ width: `${pct}%` }} />
              </div>
            </div>
          )}
          {course.error && !course.generating && (
            <ErrorBox message={`La génération s'est arrêtée : ${course.error}`} />
          )}
          {actionError && <ErrorBox message={actionError} />}
          {refreshError}
        </header>

        <section className="grid gap-3" aria-labelledby="chemin">
          <h2 id="chemin" className="sr-only">
            Le chemin du cours
          </h2>
          {course.levels.length === 0 ? (
            <p className="text-zinc-500">✨ L&apos;IA prépare les {unit.many} du cours…</p>
          ) : (
            <div className="relative xl:min-h-56">
              <PathView nodes={nodes} label={chapters ? "Chapitres du cours" : "Niveaux du parcours"} />
              <p className="note-hand absolute top-24 right-0 hidden w-56 rotate-[-3deg] xl:block">
                {revision
                  ? "L'essentiel de chaque chapitre d'abord, pour faire vite le tour du cours ; les détails ensuite, si tu veux."
                  : chapters
                    ? "Chaque chapitre se valide par son résumé express ou son examen. Ajoute-en quand tu veux."
                    : "Chaque niveau est un cours complet : son résumé express ou son examen le valide."}
              </p>
            </div>
          )}
        </section>
        {owner && chapters && course.visibility === "private" && (
          <AddChapterForm course={course} onChange={setData} />
        )}
        <CourseSources courseId={course.id} owner={owner} version={course.lessons_generated} />
        {deleteLink}
      </div>

      <aside className="grid content-start gap-4" aria-label="À propos de ce cours">
        {current && current.status === "ready" && (
          <div className="card grid gap-2">
            <p className="eyebrow">
              En cours · {unit.one} {course.levels.indexOf(current) + 1}
            </p>
            <h2 className="text-xl font-bold">{current.title}</h2>
            {current.description && <p className="text-sm text-zinc-500">{current.description}</p>}
            <Link href={`/courses/${course.id}/niveaux/${current.id}`} className="btn btn-rust btn-sm w-fit">
              Ouvrir {unit.this}
            </Link>
          </div>
        )}
        {current && current.notions.length > 0 && (
          <div className="card grid gap-2">
            <h2 className="font-sans text-base font-bold">Notions du {unit.one}</h2>
            <NotionsMastery level={current} />
          </div>
        )}
        {course.role !== "visitor" && course.levels.length > 0 && (
          <div className="card grid gap-2">
            <h2 className="font-sans text-base font-bold">Réviser avec l&apos;assistant</h2>
            <p className="text-sm text-zinc-500">
              Il mène la révision pour toi : rappels, exercices, à ton rythme et à ton niveau.
            </p>
            <Link href={`/courses/${course.id}/reviser`} className="btn btn-ghost btn-sm w-fit">
              🎓 Lancer une séance
            </Link>
          </div>
        )}
        {course.role !== "visitor" && (
          <div className="card grid gap-2">
            <h2 className="font-sans text-base font-bold">Cartes de mémorisation</h2>
            <p className="text-sm text-zinc-500">
              Question au recto, réponse au verso : quelques minutes par jour pour retenir l&apos;essentiel.
            </p>
            <Link href={`/courses/${course.id}/cartes`} className="btn btn-ghost btn-sm w-fit">
              🃏 Ouvrir le paquet
            </Link>
          </div>
        )}
        <div className="card grid gap-2">
          <h2 className="font-sans text-base font-bold">Ce cours</h2>
          <p className="text-sm text-zinc-500">
            {progress.validated}/{countUnits(course.format, progress.total)} validés ·{" "}
            {course.lessons_completed}/{course.lessons_total} étapes terminées
          </p>
          <div className="bar" aria-hidden>
            <span style={{ width: `${coursePct}%` }} />
          </div>
          {course.brief && (
            <details className="text-sm">
              <summary className="cursor-pointer text-zinc-500">Ce que tu as demandé (cadrage)</summary>
              <p className="mt-1 whitespace-pre-line text-zinc-600 dark:text-zinc-400">{course.brief}</p>
            </details>
          )}
          {canReorient(course) && <ReorientPanel key={course.id} course={course} onChange={setData} />}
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
        </div>
        <MapPlacement course={course} onChange={setData} />
        {owner && <SharePanel course={course} onChange={setData} />}
      </aside>
    </div>
  );
}
