"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import {
  api,
  type CourseFormat,
  type CourseSummary,
  type FramingTurn,
  type Level,
  LEVEL_LABELS,
  levelRange,
} from "@/lib/api";
import { FORMAT_LABELS } from "@/lib/courseFormat";
import { courseAIOptions, EMPTY_COURSE_AI, type CourseAIDraft } from "@/lib/aiRoles";
import { papersByDefault } from "@/lib/papers";
import { useResource } from "@/lib/useResource";
import { CostEstimateBox } from "./CostEstimateBox";
import { CourseAIAdvanced } from "./CourseAIAdvanced";
import { ErrorBox } from "./ErrorBox";
import { FramingChat } from "./FramingChat";
import { TopicIdeas } from "./TopicIdeas";
import { UrlImport } from "./UrlImport";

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

/** Création d'un cours (maquette M04). */
export function NewCourseView() {
  const router = useRouter();
  const { data: documents, reload: reloadDocuments } = useResource(
    useCallback(() => api.listDocuments(), []),
  );
  const [selected, setSelected] = useState<number[]>([]);
  const [topic, setTopic] = useState("");
  const [format, setFormat] = useState<CourseFormat>("parcours");
  const [level, setLevel] = useState<Level>("debutant");
  const [chosenEnd, setLevelEnd] = useState<Level>("expert");
  // Un cours en chapitres a un seul niveau.
  const levelEnd = format === "cours" ? level : chosenEnd;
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
        format,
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
        <div className="grid gap-1">
          <p className="eyebrow">Nouveau cours</p>
          <h1 className="text-4xl font-bold">Qu&apos;as-tu envie d&apos;explorer ?</h1>
        </div>
        <form onSubmit={create} className="card grid gap-4">
          <input
            aria-label="Sujet"
            placeholder="Ex. : la loi d'Ohm, l'histoire de l'art, les shaders…"
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            disabled={creating}
            className="input text-lg"
          />
          <TopicIdeas disabled={creating} onPick={setTopic} />
          {similar.length > 0 && (
            <div className="rounded-2xl border-[1.5px] border-teal-200 bg-teal-100 p-3 text-sm dark:border-teal-700 dark:bg-teal-700/20">
              <p className="font-bold text-teal-700">Un cours public existe déjà sur ce sujet :</p>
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
                className="input"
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
          <fieldset className="grid gap-1 text-sm">
            <legend className="mb-1 text-zinc-600 dark:text-zinc-400">Forme :</legend>
            <div className="flex flex-wrap gap-2">
              {(Object.keys(FORMAT_LABELS) as CourseFormat[]).map((value) => (
                <label
                  key={value}
                  className={`chip cursor-pointer ${format === value ? "border-indigo-500" : ""}`}
                  title={FORMAT_LABELS[value].help}
                >
                  <input
                    type="radio"
                    name="format"
                    value={value}
                    checked={format === value}
                    disabled={creating}
                    onChange={() => setFormat(value)}
                    className="accent-indigo-600"
                  />
                  {FORMAT_LABELS[value].title}
                </label>
              ))}
            </div>
            <p className="text-zinc-500">{FORMAT_LABELS[format].help}</p>
          </fieldset>
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <label className="flex items-center gap-2">
              {format === "cours" ? "Niveau" : "De"}
              <select
                aria-label="Niveau de départ"
                value={level}
                onChange={(e) => {
                  const start = e.target.value as Level;
                  setLevel(start);
                  if (levels.indexOf(chosenEnd) < levels.indexOf(start)) setLevelEnd(start);
                }}
                disabled={creating}
                className="input"
              >
                {levels.map((value) => (
                  <option key={value} value={value}>
                    {LEVEL_LABELS[value]}
                  </option>
                ))}
              </select>
            </label>
            {format === "parcours" && (
              <label className="flex items-center gap-2">
                à
                <select
                  aria-label="Niveau d'arrivée"
                  value={levelEnd}
                  onChange={(e) => setLevelEnd(e.target.value as Level)}
                  disabled={creating}
                  className="input"
                >
                  {levels.map((value) => (
                    <option
                      key={value}
                      value={value}
                      disabled={levels.indexOf(value) < levels.indexOf(level)}
                    >
                      {LEVEL_LABELS[value]}
                    </option>
                  ))}
                </select>
              </label>
            )}
          </div>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={generateAll}
              disabled={creating}
              onChange={(e) => setGenerateAll(e.target.checked)}
              className="accent-indigo-600"
            />
            Générer tout le cours maintenant (tous les {format === "cours" ? "chapitres" : "niveaux"} :
            leçons, tests, résumés express et examens), sans attendre de l&apos;ouvrir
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
            format={format}
            level={level}
            levelEnd={levelEnd}
            generateAll={generateAll}
            usePapers={usePapers}
          />
          <button type="submit" className="btn btn-rust w-fit" disabled={creating || topic.trim().length < 2}>
            {creating ? "Création…" : "Tracer le chemin"}
          </button>
          {createError && <ErrorBox message={createError} />}
        </form>
      </section>
    </>
  );
}
