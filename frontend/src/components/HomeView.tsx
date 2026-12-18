"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { api, type CourseSummary, type FramingTurn, type Level, LEVEL_LABELS, levelRange } from "@/lib/api";
import { courseAIOptions, EMPTY_COURSE_AI, type CourseAIDraft } from "@/lib/aiRoles";
import { papersByDefault } from "@/lib/papers";
import { usePolling, useResource } from "@/lib/useResource";
import { buttonClass } from "./blocks/Feedback";
import { CostEstimateBox } from "./CostEstimateBox";
import { CourseAIAdvanced } from "./CourseAIAdvanced";
import { ErrorBox } from "./ErrorBox";
import { UrlImport } from "./UrlImport";
import { FramingChat } from "./FramingChat";

const SUGGESTIONS = [
  "L'électricité",
  "La théorie des couleurs",
  "Les bases de Blender",
  "La mécanique newtonienne",
];

/** Cours publics proches du sujet tapé (après une courte pause de frappe). */
function useSimilar(topic: string): CourseSummary[] {
  const [found, setFound] = useState<{ topic: string; courses: CourseSummary[] }>({ topic: "", courses: [] });
  const wanted = topic.trim();
  useEffect(() => {
    if (wanted.length < 3) return;
    let cancelled = false;
    const timer = setTimeout(() => {
      api.similar(wanted).then(
        (list) => !cancelled && setFound({ topic: wanted, courses: list.map((s) => s.course) }),
        () => !cancelled && setFound({ topic: wanted, courses: [] }),
      );
    }, 500);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [wanted]);
  return found.topic === wanted && wanted.length >= 3 ? found.courses.filter((c) => c.role !== "owner") : [];
}

export function HomeView() {
  const router = useRouter();
  const {
    data: courses,
    error: loadError,
    reload: load,
  } = useResource(useCallback(() => api.listCourses(), []));
  usePolling(Boolean(courses?.some((c) => c.status === "planning" || c.generating)), load, 4000);
  const { data: documents, reload: reloadDocuments } = useResource(
    useCallback(() => api.listDocuments(), []),
  );
  const [selected, setSelected] = useState<number[]>([]);
  const [topic, setTopic] = useState("");
  const [level, setLevel] = useState<Level>("debutant");
  const [levelEnd, setLevelEnd] = useState<Level>("expert");
  const [generateAll, setGenerateAll] = useState(false);
  const [aiDraft, setAIDraft] = useState<CourseAIDraft>(EMPTY_COURSE_AI);
  // null : choix par défaut selon le niveau d'arrivée, tant que l'élève n'a pas coché/décoché.
  const [papersChoice, setPapersChoice] = useState<boolean | null>(null);
  const usePapers = papersChoice ?? papersByDefault(levelEnd);
  const levels = Object.keys(LEVEL_LABELS) as Level[];
  const similar = useSimilar(topic);
  const [creating, setCreating] = useState(false);
  // Discussion de cadrage (facultative) et son résumé, modifiable avant la création.
  const [framing, setFraming] = useState(false);
  const [brief, setBrief] = useState("");
  const [suggested, setSuggested] = useState<{ level: Level; levelEnd: Level } | null>(null);
  const [createError, setCreateError] = useState<string | null>(null);

  const create = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreating(true);
    setCreateError(null);
    try {
      const course = await api.createCourse({
        topic: topic.trim(),
        level,
        levelEnd,
        documentIds: selected,
        generateAll,
        usePapers,
        brief,
        aiOptions: courseAIOptions(aiDraft),
      });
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
          {similar.length > 0 && (
            <div className="rounded-lg border border-emerald-300 bg-emerald-50 p-3 text-sm dark:border-emerald-800 dark:bg-emerald-950">
              <p className="font-medium">Un cours public existe déjà sur ce sujet :</p>
              <ul className="mt-1 grid gap-1">
                {similar.map((c) => (
                  <li key={c.id}>
                    <Link href={`/courses/${c.id}`} className="text-indigo-600 hover:underline">
                      {c.title}
                    </Link>{" "}
                    <span className="text-zinc-500">
                      ({levelRange(c.level, c.level_end)}, {c.levels_total} niveaux, {c.lessons_total} étapes)
                    </span>
                  </li>
                ))}
              </ul>
              <p className="mt-1 text-zinc-600 dark:text-zinc-400">
                Tu peux le suivre, ou créer quand même le tien.
              </p>
            </div>
          )}
          {framing ? (
            <FramingChat
              topic={topic}
              disabled={creating}
              onClose={() => setFraming(false)}
              onReady={(turn: FramingTurn) => {
                setBrief(turn.brief ?? "");
                const start = turn.level ?? level;
                const end = turn.level_end ?? levelEnd;
                setSuggested(turn.level || turn.level_end ? { level: start, levelEnd: end } : null);
              }}
            />
          ) : (
            <button
              type="button"
              disabled={creating || topic.trim().length < 2}
              onClick={() => setFraming(true)}
              className="w-fit text-sm text-indigo-600 hover:underline disabled:text-zinc-400 disabled:no-underline"
            >
              💬 Préciser avec l&apos;IA avant de créer (facultatif)
            </button>
          )}
          {brief && (
            <label className="grid gap-1 text-sm">
              <span className="text-zinc-600 dark:text-zinc-400">
                Ce que le cours doit couvrir (résumé de la discussion, modifiable) :
              </span>
              <textarea
                aria-label="Résumé du cadrage"
                value={brief}
                maxLength={3000}
                rows={Math.min(10, brief.split("\n").length + 1)}
                disabled={creating}
                onChange={(e) => setBrief(e.target.value)}
                className="rounded-lg border-2 border-zinc-300 bg-transparent px-3 py-2 dark:border-zinc-700"
              />
            </label>
          )}
          {suggested && (suggested.level !== level || suggested.levelEnd !== levelEnd) && (
            <p className="text-sm">
              Niveaux conseillés : {levelRange(suggested.level, suggested.levelEnd)}.{" "}
              <button
                type="button"
                disabled={creating}
                className="text-indigo-600 hover:underline"
                onClick={() => {
                  setLevel(suggested.level);
                  setLevelEnd(suggested.levelEnd);
                }}
              >
                Appliquer
              </button>
            </p>
          )}
          {documents && (
            <fieldset className="grid gap-1 text-sm">
              <legend className="mb-1 text-zinc-600 dark:text-zinc-400">
                Partir de mes documents ou d&apos;une page web (facultatif) :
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
                  {d.source_url ? "🌐" : "📄"} {d.filename}
                </label>
              ))}
              <UrlImport
                disabled={creating}
                onImported={(doc) => {
                  setSelected((s) => [...s, doc.id]);
                  reloadDocuments();
                }}
              />
            </fieldset>
          )}
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <label className="flex items-center gap-2">
              De
              <select
                aria-label="Niveau de départ"
                value={level}
                onChange={(e) => {
                  const start = e.target.value as Level;
                  setLevel(start);
                  if (levels.indexOf(levelEnd) < levels.indexOf(start)) setLevelEnd(start);
                }}
                disabled={creating}
                className="rounded-lg border-2 border-zinc-300 bg-transparent px-3 py-2 dark:border-zinc-700"
              >
                {levels.map((value) => (
                  <option key={value} value={value}>
                    {LEVEL_LABELS[value]}
                  </option>
                ))}
              </select>
            </label>
            <label className="flex items-center gap-2">
              à
              <select
                aria-label="Niveau d'arrivée"
                value={levelEnd}
                onChange={(e) => setLevelEnd(e.target.value as Level)}
                disabled={creating}
                className="rounded-lg border-2 border-zinc-300 bg-transparent px-3 py-2 dark:border-zinc-700"
              >
                {levels.map((value) => (
                  <option key={value} value={value} disabled={levels.indexOf(value) < levels.indexOf(level)}>
                    {LEVEL_LABELS[value]}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={generateAll}
              disabled={creating}
              onChange={(e) => setGenerateAll(e.target.checked)}
              className="accent-indigo-600"
            />
            Générer tout le cours maintenant (tous les niveaux : leçons, tests, résumés express et examens),
            sans attendre de l&apos;ouvrir
          </label>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={usePapers}
              disabled={creating}
              onChange={(e) => setPapersChoice(e.target.checked)}
              className="accent-indigo-600"
            />
            S&apos;appuyer sur de vrais papiers scientifiques (cités dans les leçons ; conseillé à partir du
            niveau avancé)
          </label>
          <CourseAIAdvanced draft={aiDraft} onChange={setAIDraft} disabled={creating} />
          <CostEstimateBox
            level={level}
            levelEnd={levelEnd}
            generateAll={generateAll}
            usePapers={usePapers}
          />
          <button
            type="submit"
            className={`${buttonClass} w-fit`}
            disabled={creating || topic.trim().length < 2}
          >
            {creating ? "Création…" : "Créer le cours"}
          </button>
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
                  {levelRange(c.level, c.level_end)} ·{" "}
                  {c.status === "planning"
                    ? "✨ l'IA prépare le plan…"
                    : c.status === "failed"
                      ? "⚠️ création échouée"
                      : `${c.lessons_completed}/${c.lessons_total} étapes`}
                  {c.status === "ready" &&
                    c.levels_total > 0 &&
                    ` · ${c.levels_validated}/${c.levels_total} niveau${c.levels_total > 1 ? "x" : ""} validé${c.levels_validated > 1 ? "s" : ""}`}
                  {c.generating && ` · ✨ génération ${c.lessons_generated}/${c.lessons_total}`}
                  {c.visibility === "public" && " · 🌍 public"}
                  {c.role === "reader" && " · partagé avec toi"}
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
