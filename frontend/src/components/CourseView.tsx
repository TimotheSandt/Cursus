"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useState } from "react";
import { api, type CourseLevel, LEVEL_LABELS, levelRange } from "@/lib/api";
import { canWrite } from "@/lib/coauthors";
import { canRegenerate } from "@/lib/publish";
import { countUnits, isChapters, unitWords } from "@/lib/courseFormat";
import {
  allLessons,
  courseBusy,
  currentLevel,
  findLevel,
  isFurther,
  levelNodeState,
  levelsInProgress,
  type PathTree,
  pathTree,
  routeLabel,
  validatedLabel,
} from "@/lib/levels";
import { usePolling, useResource } from "@/lib/useResource";
import { useCourseNav } from "@/lib/navCourse";
import { BranchingPath, type PathBranch } from "./BranchingPath";
import { buttonClass } from "./blocks/Feedback";
import { CourseExercises } from "./CourseExercises";
import { CourseSources } from "./CourseSources";
import { ErrorBox } from "./ErrorBox";
import { PaperCard } from "./PaperCard";
import { CourseChapters } from "./CourseChapters";
import { CourseDocuments } from "./CourseDocuments";
import { CourseMistakes } from "./CourseMistakes";
import { type PathNode, PathView } from "./PathView";
import { MapPlacement } from "./MapPlacement";
import { RegeneratePanel } from "./RegeneratePanel";
import { AlreadySeen } from "./AlreadySeen";
import { ClaudePanel } from "./ClaudePanel";
import { ReportCourse } from "./ReportCourse";
import { AuthorsCard } from "./AuthorsCard";
import { SharePanel } from "./SharePanel";
import { NotionsMastery } from "./NotionsMastery";
import { StopButton, StoppedNote } from "./StopGeneration";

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
  useCourseNav(course);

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

  const giveToClaude = async () => {
    setError(null);
    try {
      setData(await api.setClaudeWriter(course.id, true));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  // Plan raté après une régénération : l'ancien contenu (et la progression) est encore là, et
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

  // Le créateur et ses co-auteurs font écrire ; seul le créateur partage et supprime.
  const owner = course.role === "owner";
  const writer = canWrite(course.role);
  const unit = unitWords(course.format);
  const chapters = isChapters(course.format);
  // Un cours n'a pas de niveau (l'assistant le voit en révisant) ; un parcours : la plage.
  const levelsText = chapters
    ? "Cours · à réviser avec l'assistant"
    : levelRange(course.level, course.level_end);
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

  // L'assistant est l'outil principal pour travailler le cours ; le parcours est une option.
  const coach = course.role !== "visitor" && course.levels.some((lv) => lv.status === "ready");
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

  const claude = owner && !!course.claude_app;
  if (claude && course.status !== "ready") {
    return (
      <div className="grid gap-4">
        <header className="grid gap-1">
          <p className="eyebrow">{levelsText}</p>
          <h1 className="text-4xl leading-tight font-bold">{course.title || course.topic}</h1>
        </header>
        {course.error && <ErrorBox message={`L'écriture s'est arrêtée : ${course.error}`} />}
        <ClaudePanel course={course} onChange={load} onProgress={load} />
        {actionError && <ErrorBox message={actionError} />}
        {refreshError}
        {deleteLink}
      </div>
    );
  }
  if (course.status === "planning") {
    return (
      <div className="card grid gap-2 border-dashed p-6 text-center">
        <p className="text-sm text-zinc-500">{levelsText}</p>
        <p className="text-lg">✨ L&apos;IA prépare le plan de « {course.topic} »…</p>
        <p className="text-sm text-zinc-500">
          Ça prend en général une à deux minutes. Tu peux quitter la page, ça continue sans toi.
        </p>
        {writer && (
          <StopButton
            courseId={course.id}
            onStopped={setData}
            hint="Le plan en cours sera abandonné ; tu pourras le relancer."
            className="justify-center"
          />
        )}
        {refreshError}
      </div>
    );
  }
  if (course.status === "failed") {
    return (
      <div className="grid gap-4">
        <h1 className="text-2xl font-bold">{course.topic}</h1>
        {course.stopped ? (
          <StoppedNote
            title="Création du plan arrêtée."
            text="Rien n'a été gardé de ce plan : relance-le quand tu veux."
          />
        ) : (
          <ErrorBox message={`La création du plan a échoué : ${course.error ?? "erreur inconnue"}`} />
        )}
        {writer && (
          <div className="flex flex-wrap gap-3">
            <button type="button" className={`${buttonClass} w-fit`} onClick={replan}>
              Relancer
            </button>
            {owner && (
              <button type="button" className="btn btn-ghost" onClick={giveToClaude}>
                Écrire avec mon app d&apos;IA
              </button>
            )}
          </div>
        )}
        {actionError && <ErrorBox message={actionError} />}
        {deleteLink}
      </div>
    );
  }

  const missing = course.lessons_total - course.lessons_generated;
  // Niveaux que l'app n'a pas encore planifiés (« pour aller plus loin » : facultatif).
  const unplanned = course.levels.some((l) => l.status !== "ready" && !isFurther(l));
  const toWrite = course.generating || unplanned || (missing > 0 && !chapters);
  // Plan d'un niveau du parcours raté, ou jamais fait (génération arrêtée avant).
  const unplannedLevels = course.levels.some(
    (l) => l.status === "failed" || (l.status === "todo" && !isFurther(l)),
  );
  // Une leçon s'écrit seule (demandée, ou prise d'avance), hors de toute génération du cours.
  const writingAlone = course.generating ? undefined : allLessons(course).find((l) => l.generating);
  const current = currentLevel(course.levels, course.chosen_path);
  const tree = pathTree(course.levels);
  // Plusieurs chemins peuvent être en cours en même temps, chacun à son rythme.
  const inProgress = chapters ? [] : levelsInProgress(tree);
  const pct = course.lessons_total ? Math.round((course.lessons_generated / course.lessons_total) * 100) : 0;

  const nodeOf = (level: CourseLevel): PathNode => {
    // Rang du niveau sur sa route (tronc commun, puis son chemin).
    const i = findLevel(course.levels, level.id)?.index ?? 0;
    const state = levelNodeState(level, inProgress);
    const validated = validatedLabel(level);
    return {
      key: level.id,
      state,
      glyph: state === "done" ? "✓" : state === "now" ? "▶" : isFurther(level) ? "✦" : String(i + 1),
      href: `/courses/${course.id}/niveaux/${level.id}`,
      ariaLabel: `${unit.One} ${i + 1} : ${level.title}`,
      label: level.title,
      detail:
        level.status === "planning"
          ? `✨ ${claude ? "ton app" : "l'IA"} prépare ${unit.this}…`
          : level.status === "todo"
            ? claude && !isFurther(level)
              ? "à écrire par ton app"
              : !isFurther(level)
                ? "plan pas encore écrit"
                : "Facultatif · préparé quand tu l'ouvres"
            : level.status === "failed"
              ? "⚠️ préparation échouée"
              : `${chapters ? `${unit.One} ${i + 1}` : LEVEL_LABELS[level.level]} · ${validated ?? `${level.lessons_completed}/${level.lessons_total} étapes`}${
                  level.already_seen ? " · 👀 presque déjà fait" : ""
                }${
                  level.generating ? ` · ✨ écriture ${level.lessons_generated}/${level.lessons_total}` : ""
                }`,
    };
  };
  const branchOf = (t: PathTree): PathBranch => ({
    key: routeLabel(t.path),
    name: t.path[t.path.length - 1],
    nodes: t.levels.map(nodeOf),
    branches: t.children.map(branchOf),
    started: t.started,
    chosen: t.path.every((name, i) => course.chosen_path?.[i] === name),
    tag: t.done ? "✓ terminé" : t.started ? "en cours" : undefined,
    summary: [
      countUnits(course.format, t.levels.length),
      t.children.length > 0 && `puis ${t.children.length} chemins`,
    ]
      .filter(Boolean)
      .join(", "),
  });
  const alsoInProgress = inProgress.filter((lv) => lv.id !== current?.id && lv.path?.length);
  const coursePct = course.steps_total ? Math.round((course.steps_completed / course.steps_total) * 100) : 0;

  return (
    <div className="grid grid-cols-1 gap-8 lg:grid-cols-[minmax(0,1fr)_320px] lg:grid-rows-[auto_1fr] lg:gap-y-6">
      <div className="grid grid-cols-1 content-start gap-6">
        <header className="grid gap-2">
          <p className="eyebrow">
            {levelsText}
            {course.visibility === "public" && " · public"}
            {course.role === "author" && " · tu es co-auteur"}
            {course.role === "reader" && " · partagé avec toi"}
          </p>
          <h1 className="text-4xl leading-tight font-bold">{course.title}</h1>
          <p className="reading text-zinc-600 dark:text-zinc-400">{course.description}</p>
          <div className="mt-2 flex flex-wrap items-center gap-3">
            {coach && (
              <Link href={`/courses/${course.id}/reviser`} className="btn btn-rust">
                🎓 Réviser avec l&apos;assistant
              </Link>
            )}
            {course.next_lesson_id && !chapters && (
              <Link
                href={course.path_choice ? "#chemins" : `/lessons/${course.next_lesson_id}`}
                className={coach ? "btn btn-ghost" : "btn btn-rust"}
              >
                {course.path_choice
                  ? "Choisir mon chemin"
                  : course.lessons_completed
                    ? "Reprendre le parcours"
                    : "Suivre le parcours"}
              </Link>
            )}
            {course.role === "visitor" && (
              <button type="button" onClick={followCourse} className="btn btn-ghost">
                Ajouter à mes cours
              </button>
            )}
            {writer && !chapters && (missing > 0 || unplannedLevels) && !course.generating && !claude && (
              <>
                <button type="button" onClick={generateAll} className="btn btn-ghost">
                  {course.error || (course.stopped && course.full_generation)
                    ? "Reprendre la génération"
                    : "Tout générer"}
                </button>
                {owner && (
                  <button
                    type="button"
                    onClick={giveToClaude}
                    className="text-sm text-indigo-600 hover:underline dark:text-indigo-300"
                  >
                    Écrire la suite avec mon app d&apos;IA
                  </button>
                )}
              </>
            )}
          </div>
          {course.generating && !claude && (
            <div className="grid gap-2 text-sm">
              {chapters ? (
                <p role="status">✨ L&apos;IA prépare les chapitres du cours…</p>
              ) : (
                <div className="grid gap-1" role="status">
                  <p>
                    ✨ Génération du cours : {course.lessons_generated}/{course.lessons_total} étapes écrites
                  </p>
                  <div className="bar">
                    <span style={{ width: `${pct}%` }} />
                  </div>
                </div>
              )}
              {writer && (
                <StopButton
                  courseId={course.id}
                  onStopped={setData}
                  hint={chapters ? "Les chapitres déjà prêts restent." : undefined}
                />
              )}
            </div>
          )}
          {writingAlone && writer && !claude && (
            <div className="grid gap-2 text-sm">
              <p role="status">✨ L&apos;IA écrit « {writingAlone.title} »…</p>
              <StopButton courseId={course.id} onStopped={setData} label="Arrêter l'écriture" />
            </div>
          )}
          {course.stopped && !course.generating && !writingAlone && <StoppedNote text={course.stopped} />}
          {course.error && !course.generating && (
            <ErrorBox message={`La génération s'est arrêtée : ${course.error}`} />
          )}
          {course.removed_reason && (
            <p className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-300">
              L&apos;administrateur a retiré ce cours du partage : « {course.removed_reason} ». Il reste dans
              tes cours et tu peux continuer à le suivre.
            </p>
          )}
          {actionError && <ErrorBox message={actionError} />}
          {refreshError}
        </header>
        {claude && toWrite && <ClaudePanel course={course} onChange={load} onProgress={load} />}

        <section className="grid gap-3" aria-labelledby="chemin">
          <h2 id="chemin" className="sr-only">
            Le chemin du cours
          </h2>
          {course.levels.length === 0 ? (
            <p className="text-zinc-500">✨ L&apos;IA prépare les {unit.many} du cours…</p>
          ) : chapters ? (
            <CourseChapters course={course} onChange={setData} />
          ) : (
            <>
              <div className="relative xl:min-h-56">
                {tree.children.length > 0 ? (
                  <BranchingPath
                    head={tree.levels.map(nodeOf)}
                    branches={tree.children.map(branchOf)}
                    label="Tronc commun du parcours"
                    forkId="chemins"
                  />
                ) : (
                  <PathView nodes={tree.levels.map(nodeOf)} label="Niveaux du parcours" />
                )}
                {tree.children.length === 0 && !course.levels.some((l) => l.already_seen) && (
                  <p className="note-hand absolute top-24 right-0 hidden w-56 rotate-[-3deg] xl:block">
                    Tu connais déjà un niveau ? Son résumé express puis son examen le valident vite.
                  </p>
                )}
              </div>
              {tree.children.length > 0 && (
                <p className="text-sm text-zinc-500">
                  {course.path_choice && "C'est le moment de choisir : ouvre le chemin qui te plaît. "}
                  Un seul chemin suffit pour finir le parcours, mais tu peux en suivre plusieurs en même
                  temps, chacun à ton rythme. Tu connais déjà un niveau ? Son résumé express puis son examen
                  le valident vite.
                </p>
              )}
            </>
          )}
        </section>
        <CourseMistakes courseId={course.id} />
      </div>

      {/* Du plus utile au moins utile : où j'en suis, ce que je travaille, puis les outils. */}
      <aside className="grid content-start gap-4 lg:row-span-2" aria-label="À propos de ce cours">
        {writer && chapters && <CourseDocuments course={course} onChange={setData} />}
        {current && current.status === "ready" && !chapters && (
          <div className="card grid gap-2">
            <p className="eyebrow">
              En cours · {unit.one} {(findLevel(course.levels, current.id)?.index ?? 0) + 1}
              {!!current.path?.length && ` · ${routeLabel(current.path)}`}
            </p>
            <h2 className="text-xl font-bold">{current.title}</h2>
            {current.description && <p className="text-sm text-zinc-500">{current.description}</p>}
            <Link href={`/courses/${course.id}/niveaux/${current.id}`} className="btn btn-rust btn-sm w-fit">
              Ouvrir {unit.this}
            </Link>
            {current.already_seen && <AlreadySeen />}
            {current.recap_lesson_id && (
              <Link
                href={`/lessons/${current.recap_lesson_id}`}
                className="w-fit text-sm text-indigo-600 hover:underline"
              >
                ⚡ Je connais déjà : résumé express puis examen
              </Link>
            )}
          </div>
        )}
        {alsoInProgress.length > 0 && (
          <div className="card grid gap-2">
            <h2 className="font-sans text-base font-bold">
              {alsoInProgress.length > 1 ? "Tes autres chemins en cours" : "Ton autre chemin en cours"}
            </h2>
            <ul className="grid gap-2 text-sm">
              {alsoInProgress.map((lv) => (
                <li key={lv.id}>
                  <Link
                    href={
                      lv.next_lesson_id
                        ? `/lessons/${lv.next_lesson_id}`
                        : `/courses/${course.id}/niveaux/${lv.id}`
                    }
                    className="font-semibold text-indigo-600 hover:underline dark:text-indigo-300"
                  >
                    Reprendre {routeLabel(lv.path ?? [])} →
                  </Link>
                  <span className="block text-zinc-500">{lv.title}</span>
                </li>
              ))}
            </ul>
          </div>
        )}
        {writer && !claude && course.visibility !== "public" && (
          <AuthorsCard course={course} onChange={setData} />
        )}
        <div className="card grid gap-2">
          <h2 className="font-sans text-base font-bold">Ce cours</h2>
          {chapters ? (
            <p className="text-sm text-zinc-500">
              {countUnits(course.format, course.levels.length)} ·{" "}
              {course.levels.reduce((n, lv) => n + lv.modules.filter((m) => m.kind === "module").length, 0)}{" "}
              petits chapitres · {course.lessons_total} points à réviser avec l&apos;assistant
            </p>
          ) : (
            <>
              <p className="text-sm text-zinc-500">
                {course.levels_validated}/{countUnits(course.format, course.levels_total)} validés ·{" "}
                {course.steps_completed}/{course.steps_total} étapes terminées
                {tree.children.length > 0 && " (tronc commun et chemins commencés, ou un premier chemin)"}
              </p>
              <div className="bar" aria-hidden>
                <span style={{ width: `${coursePct}%` }} />
              </div>
            </>
          )}
          {course.brief && (
            <details className="text-sm">
              <summary className="cursor-pointer text-zinc-500">Ce que tu as demandé (cadrage)</summary>
              <p className="mt-1 whitespace-pre-line text-zinc-600 dark:text-zinc-400">{course.brief}</p>
            </details>
          )}
          {canRegenerate(course) && <RegeneratePanel key={course.id} course={course} onChange={setData} />}
          {!(writer && chapters) && course.documents.length > 0 && (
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
        {current && current.notions.length > 0 && !chapters && (
          <div className="card grid gap-2">
            <h2 className="font-sans text-base font-bold">Notions du {unit.one}</h2>
            <NotionsMastery level={current} />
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
        <CourseExercises course={course} />
        <MapPlacement course={course} onChange={setData} />
        {owner && <SharePanel course={course} onChange={setData} />}
      </aside>

      {/* Sous le chemin sur grand écran ; tout en bas, après la colonne, sur une seule colonne. */}
      <div className="grid grid-cols-1 content-start gap-6">
        <CourseSources courseId={course.id} owner={writer} version={course.lessons_generated} />
        {deleteLink}
        {!owner && course.visibility === "public" && <ReportCourse courseId={course.id} />}
      </div>
    </div>
  );
}
