"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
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
import { FORMAT_LABELS, isChapters } from "@/lib/courseFormat";
import { uploadAll } from "@/lib/fileDrop";
import { courseAIOptions, EMPTY_COURSE_AI, type CourseAIDraft } from "@/lib/aiRoles";
import { placeFromParams } from "@/lib/ideas";
import { papersByDefault } from "@/lib/papers";
import { useResetOnHide, useResource } from "@/lib/useResource";
import { CostEstimateBox } from "./CostEstimateBox";
import { CourseAIAdvanced } from "./CourseAIAdvanced";
import { ErrorBox } from "./ErrorBox";
import { FileDropZone, useDropTarget, useFileDrag } from "./FileDropZone";
import { IdeaStar, SavedIdeasList, useSavedIdeas } from "./SavedIdeas";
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
  // « En faire un cours » (culture G) arrive avec le sujet : /nouveau?sujet=…
  const searchParams = useSearchParams();
  const { data: documents, reload: reloadDocuments } = useResource(
    useCallback(() => api.listDocuments(), []),
  );
  const [selected, setSelected] = useState<number[]>([]);
  const [topic, setTopic] = useState(() => searchParams.get("sujet")?.slice(0, 200) ?? "");
  // Depuis la carte du savoir : /nouveau?domaine=…&discipline=… (idées de ce domaine).
  const place = placeFromParams(searchParams);
  const [format, setFormat] = useState<CourseFormat>("parcours");
  const [level, setLevel] = useState<Level>("debutant");
  const [chosenEnd, setLevelEnd] = useState<Level>("expert");
  // Un cours n'a pas de niveau à choisir : l'assistant voit le niveau en révisant.
  const levelAuto = isChapters(format);
  const levelEnd = isChapters(format) ? level : chosenEnd;
  const [chosenAll, setGenerateAll] = useState(false);
  // Rien ne s'écrit à l'avance dans un cours (il se révise avec l'assistant).
  const generateAll = chosenAll && !isChapters(format);
  const [aiDraft, setAIDraft] = useState<CourseAIDraft>(EMPTY_COURSE_AI);
  // null : choix par défaut selon le niveau d'arrivée, tant que l'élève n'a pas coché/décoché.
  const [papersChoice, setPapersChoice] = useState<boolean | null>(null);
  const usePapers = papersChoice ?? papersByDefault(levelEnd);
  const levels = Object.keys(LEVEL_LABELS) as Level[];
  const similar = useSimilar(topic);
  // Idées gardées pour plus tard (« Intéressant ») : rien n'est généré avant la création.
  const saved = useSavedIdeas();
  const typed = topic.trim();
  const [creating, setCreating] = useState(false);
  // Au retour sur la page (gardée par Next), le cours créé n'est plus « en création ».
  useResetOnHide(() => setCreating(false));
  // Discussion de cadrage (facultative) et son résumé, modifiable avant la création.
  const [framing, setFraming] = useState(false);
  const [brief, setBrief] = useState("");
  const [suggested, setSuggested] = useState<{ level: Level; levelEnd: Level } | null>(null);
  const [createError, setCreateError] = useState<string | null>(null);
  // Documents déjà pris par un autre cours : cachés, sauf sur demande ou s'ils sont cochés.
  const [showUsed, setShowUsed] = useState(false);
  const shownDocuments = (documents ?? []).filter(
    (d) => showUsed || d.course_count === 0 || selected.includes(d.id),
  );
  // Fichiers glissés sur le formulaire : importés, cochés, et les options s'ouvrent pour les montrer.
  const [optionsOpen, setOptionsOpen] = useState(false);
  const [uploading, setUploading] = useState<string | null>(null);
  const [uploadErrors, setUploadErrors] = useState<string[]>([]);
  const addFiles = async (files: File[]) => {
    setOptionsOpen(true);
    setUploadErrors([]);
    const { uploaded, errors } = await uploadAll(files, api.uploadDocument, setUploading);
    setUploading(null);
    setUploadErrors(errors);
    if (uploaded.length) {
      setSelected((s) => [...s, ...uploaded.map((d) => d.id).filter((id) => !s.includes(id))]);
      reloadDocuments();
    }
  };
  const pageDragging = useFileDrag();
  const formDrop = useDropTarget(addFiles, creating || uploading !== null);
  const hiddenDocuments = (documents?.length ?? 0) - shownDocuments.length;
  const optionsSummary = [
    selected.length ? `${selected.length} source${selected.length > 1 ? "s" : ""}` : "sans document",
    usePapers ? "papiers scientifiques" : null,
    generateAll ? "tout générer" : "écrit au fil de l'eau",
  ]
    .filter(Boolean)
    .join(" · ");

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
        levelAuto,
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
        <form onSubmit={create} className="card relative grid gap-6 p-7">
          {pageDragging && !creating && uploading === null && (
            <div
              data-testid="form-drop"
              data-state={formDrop.over ? "over" : "ready"}
              className={`absolute inset-0 z-20 grid place-items-center rounded-[inherit] border-[3px] border-dashed p-6 text-center backdrop-blur-sm transition-colors ${
                formDrop.over
                  ? "border-solid border-red-600 bg-red-50/95 ring-4 ring-red-200 dark:border-red-400 dark:bg-red-950/90 dark:ring-red-500/30"
                  : "border-indigo-500 bg-indigo-50/90 dark:border-amber-300 dark:bg-zinc-950/85"
              }`}
              {...formDrop.handlers}
            >
              <div className="pointer-events-none grid gap-2">
                <span className="text-5xl" aria-hidden>
                  📥
                </span>
                <span className="text-xl font-bold">
                  {formDrop.over ? "Lâche pour importer" : "Dépose tes documents ici"}
                </span>
                <span className="text-sm text-zinc-600 dark:text-zinc-300">
                  Le cours s&apos;appuiera dessus · PDF, DOCX, texte, code, données · 20 Mo max par fichier
                </span>
              </div>
            </div>
          )}
          <div className="flex items-center gap-2">
            <input
              aria-label="Sujet"
              placeholder="Ex. : la loi d'Ohm, l'histoire de l'art, les shaders…"
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              disabled={creating}
              className="input min-w-0 flex-1 text-lg"
            />
            {typed.length >= 2 && (
              <IdeaStar
                topic={typed}
                saved={saved.isSaved(typed)}
                disabled={creating}
                onToggle={() => saved.toggle({ topic: typed, source: "manuel" })}
              />
            )}
          </div>
          <TopicIdeas disabled={creating} onPick={setTopic} saved={saved} place={place} />
          <SavedIdeasList saved={saved} disabled={creating} onPick={setTopic} />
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
              documentIds={selected}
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
          {suggested && !levelAuto && (suggested.level !== level || suggested.levelEnd !== levelEnd) && (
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
          <fieldset className="grid gap-1 text-sm">
            <legend className="mb-1 font-bold text-zinc-600 dark:text-zinc-400">Forme</legend>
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
          {levelAuto ? (
            <p className="text-sm text-zinc-500">
              Pas de niveau à choisir : l&apos;assistant voit où tu en es au point de départ et pendant les
              révisions. Rien n&apos;est écrit à l&apos;avance : les chapitres servent à choisir ce que tu
              révises.
            </p>
          ) : (
            <div className="flex flex-wrap items-center gap-3">
              <span className="text-sm font-bold text-zinc-600 dark:text-zinc-400">Niveaux</span>
              <label className="flex items-center gap-2 text-sm">
                De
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
              <label className="flex items-center gap-2 text-sm">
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
            </div>
          )}
          <details
            open={optionsOpen}
            onToggle={(e) => setOptionsOpen(e.currentTarget.open)}
            className="group rounded-2xl border border-zinc-200 dark:border-zinc-800"
          >
            <summary className="flex cursor-pointer list-none flex-wrap items-center gap-x-3 gap-y-1 px-5 py-4">
              <span className="font-bold">Options</span>
              <span className="text-sm text-zinc-500">{optionsSummary}</span>
              <span className="ml-auto text-zinc-400 transition-transform group-open:rotate-180" aria-hidden>
                ▾
              </span>
            </summary>
            <div className="grid gap-6 border-t border-zinc-200 px-5 py-5 dark:border-zinc-800">
              {documents && (
                <fieldset className="grid gap-2 text-sm">
                  <legend className="mb-2 font-bold text-zinc-600 dark:text-zinc-400">
                    Partir de mes documents ou d&apos;une page web
                  </legend>
                  {shownDocuments.map((d) => (
                    <label key={d.id} className="flex items-center gap-2">
                      <input
                        type="checkbox"
                        disabled={creating}
                        checked={selected.includes(d.id)}
                        onChange={(e) =>
                          setSelected((s) =>
                            e.target.checked ? [...s, d.id] : s.filter((id) => id !== d.id),
                          )
                        }
                      />
                      {d.source_url ? "🌐" : "📄"} {d.filename}
                    </label>
                  ))}
                  {hiddenDocuments > 0 && (
                    <button
                      type="button"
                      className="w-fit text-zinc-500 hover:underline"
                      onClick={() => setShowUsed(true)}
                    >
                      Réutiliser un document déjà pris par un autre cours ({hiddenDocuments})
                    </button>
                  )}
                  <FileDropZone
                    compact
                    onFiles={addFiles}
                    busy={uploading}
                    disabled={creating}
                    label="Ajouter des fichiers : glisse-les ici ou clique pour choisir"
                  />
                  {uploadErrors.map((message, i) => (
                    <ErrorBox key={`${i}-${message}`} message={message} />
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
              <fieldset className="grid gap-3 text-sm">
                <legend className="mb-2 font-bold text-zinc-600 dark:text-zinc-400">Écriture du cours</legend>
                {!levelAuto && (
                  <label className="flex items-start gap-2">
                    <input
                      type="checkbox"
                      checked={generateAll}
                      disabled={creating}
                      onChange={(e) => setGenerateAll(e.target.checked)}
                      className="mt-1"
                    />
                    <span>
                      Tout générer maintenant
                      <span className="block text-zinc-500">
                        Tous les niveaux (leçons, tests, résumés express, examens) sans attendre de les
                        ouvrir.
                      </span>
                    </span>
                  </label>
                )}
                <label className="flex items-start gap-2">
                  <input
                    type="checkbox"
                    checked={usePapers}
                    disabled={creating}
                    onChange={(e) => setPapersChoice(e.target.checked)}
                    className="mt-1"
                  />
                  <span>
                    S&apos;appuyer sur de vrais papiers scientifiques
                    <span className="block text-zinc-500">
                      Cités dans les leçons ; conseillé à partir du niveau avancé.
                    </span>
                  </span>
                </label>
              </fieldset>
              <CourseAIAdvanced draft={aiDraft} onChange={setAIDraft} disabled={creating} />
            </div>
          </details>
          <div className="grid gap-3">
            <button
              type="submit"
              className="btn btn-rust w-fit px-8 py-3 text-base"
              disabled={creating || topic.trim().length < 2}
            >
              {creating ? "Création…" : "Tracer le chemin"}
            </button>
            <CostEstimateBox
              format={format}
              level={levelAuto ? "intermediaire" : level}
              levelEnd={levelAuto ? "intermediaire" : levelEnd}
              generateAll={generateAll}
              usePapers={usePapers}
            />
          </div>
          {createError && <ErrorBox message={createError} />}
        </form>
      </section>
    </>
  );
}
