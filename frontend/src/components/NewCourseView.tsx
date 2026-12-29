"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { api, type CourseFormat, type CourseSummary, type FramingTurn, levelRange } from "@/lib/api";
import { FORMAT_LABELS, isChapters } from "@/lib/courseFormat";
import { uploadAll } from "@/lib/fileDrop";
import { parseOptionalLimit } from "@/lib/coauthors";
import { courseAIOptions, EMPTY_COURSE_AI, type CourseAIDraft } from "@/lib/aiRoles";
import { placeFromParams } from "@/lib/ideas";
import { papersByDefault } from "@/lib/papers";
import { useResetOnHide, useResource } from "@/lib/useResource";
import { CostEstimateBox } from "./CostEstimateBox";
import { CourseAIAdvanced } from "./CourseAIAdvanced";
import { CoauthorsSection, NO_COAUTHORS } from "./CoauthorsField";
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

function WriterChoice({
  title,
  help,
  checked,
  disabled,
  onChoose,
}: {
  title: string;
  help: string;
  checked: boolean;
  disabled: boolean;
  onChoose: () => void;
}) {
  return (
    <label
      className={`flex cursor-pointer items-start gap-3 rounded-2xl border-[1.5px] p-4 ${
        checked ? "border-indigo-500" : "border-zinc-200 dark:border-zinc-800"
      }`}
    >
      <input
        type="radio"
        name="writer"
        checked={checked}
        disabled={disabled}
        onChange={onChoose}
        className="mt-1 accent-indigo-600"
      />
      <span className="grid gap-0.5">
        <span className="font-bold">{title}</span>
        <span className="text-zinc-500">{help}</span>
      </span>
    </label>
  );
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
  // Aucun niveau à choisir : un parcours va des bases à l'expert ; dans un cours, l'assistant voit
  // le niveau en révisant.
  const chapters = isChapters(format);
  const [chosenAll, setGenerateAll] = useState(false);
  // Rien ne s'écrit à l'avance dans un cours (il se révise avec l'assistant).
  const wantsAll = chosenAll && !chapters;
  const [aiDraft, setAIDraft] = useState<CourseAIDraft>(EMPTY_COURSE_AI);
  // null : choix par défaut selon la forme, tant que l'élève n'a pas coché/décoché.
  const [papersChoice, setPapersChoice] = useState<boolean | null>(null);
  const usePapers = papersChoice ?? papersByDefault(chapters ? "debutant" : "expert");
  const similar = useSimilar(topic);
  // Idées gardées pour plus tard (« Intéressant ») : rien n'est généré avant la création.
  const saved = useSavedIdeas();
  const typed = topic.trim();
  const [creating, setCreating] = useState(false);
  // Cours créé, mais une invitation n'est pas partie : on le dit avant d'y aller.
  const [created, setCreated] = useState<number | null>(null);
  // Au retour sur la page (gardée par Next), le cours créé n'est plus « en création ».
  useResetOnHide(() => {
    setCreating(false);
    setCreated(null);
  });
  // Discussion de cadrage (facultative) et son résumé, modifiable avant la création.
  const [framing, setFraming] = useState(false);
  const [brief, setBrief] = useState("");
  // Qui écrit : les IA de Réglages, ou l'app Claude de l'élève (tant qu'il n'a pas choisi : Claude
  // s'il n'a aucune IA, sinon ses IA).
  const { data: settings } = useResource(useCallback(() => api.getSettings(), []));
  const [writer, setWriter] = useState<"ia" | "claude" | null>(null);
  const claudeApp = (writer ?? (settings?.connections.length === 0 ? "claude" : "ia")) === "claude";
  const generateAll = wantsAll && !claudeApp;
  const [coauthors, setCoauthors] = useState(NO_COAUTHORS);
  // Un cours écrit depuis l'app Claude l'est par une seule personne.
  const invited = claudeApp ? [] : coauthors.names;
  const wrongLimit = invited.length > 0 && parseOptionalLimit(coauthors.limit) === undefined;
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
    claudeApp ? "écrit par Claude" : generateAll ? "tout générer" : "écrit au fil de l'eau",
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
        documentIds: selected,
        generateAll,
        usePapers,
        brief,
        aiOptions: claudeApp ? null : courseAIOptions(aiDraft),
        claudeApp,
      });
      const limit = parseOptionalLimit(coauthors.limit) ?? null;
      const failed: string[] = [];
      for (const name of invited) {
        try {
          await api.inviteAuthor(course.id, name, limit);
        } catch (err) {
          failed.push(`${name} (${err instanceof Error ? err.message : String(err)})`);
        }
      }
      if (failed.length > 0) {
        setCreated(course.id);
        setCreateError(`Le cours est créé, mais l'invitation n'est pas partie pour ${failed.join(", ")}`);
        return;
      }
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
          {claudeApp ? null : framing ? (
            <FramingChat
              topic={topic}
              documentIds={selected}
              disabled={creating}
              onClose={() => setFraming(false)}
              onReady={(turn: FramingTurn) => setBrief(turn.brief ?? "")}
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
          {brief && !claudeApp && (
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
          {chapters ? (
            <p className="text-sm text-zinc-500">
              Pas de niveau à choisir : l&apos;assistant voit où tu en es au point de départ et pendant les
              révisions. Rien n&apos;est écrit à l&apos;avance : les chapitres servent à choisir ce que tu
              révises.
            </p>
          ) : (
            <p className="text-sm text-zinc-500">
              Pas de niveau à choisir : tu pars des bases. Un niveau que tu connais déjà se passe vite avec
              son résumé express puis son examen, et tu t&apos;arrêtes quand tu veux. Tu veux plusieurs
              directions ? Cite-les dans le sujet (ex. : « l&apos;IA : images et texte »).
            </p>
          )}
          <fieldset className="grid gap-2 text-sm">
            <legend className="mb-1 font-bold text-zinc-600 dark:text-zinc-400">Qui écrit le cours ?</legend>
            <div className="grid gap-2 sm:grid-cols-2">
              <WriterChoice
                title="Claude, dans ton app"
                help="Avec ton abonnement Claude, sans clé. Vous en parlez ensemble, et tu choisis combien de leçons écrire."
                checked={claudeApp}
                disabled={creating}
                onChoose={() => setWriter("claude")}
              />
              <WriterChoice
                title="Les IA de tes Réglages"
                help={
                  settings?.connections.length === 0
                    ? "Aucune pour l'instant : ajoute d'abord une clé dans Réglages."
                    : "Tout se passe ici, sur le site, avec tes clés."
                }
                checked={!claudeApp}
                disabled={creating}
                onChoose={() => setWriter("ia")}
              />
            </div>
          </fieldset>
          {!claudeApp && <CoauthorsSection draft={coauthors} onChange={setCoauthors} disabled={creating} />}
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
                {!chapters && !claudeApp && (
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
              {!claudeApp && <CourseAIAdvanced draft={aiDraft} onChange={setAIDraft} disabled={creating} />}
            </div>
          </details>
          <div className="grid gap-3">
            <button
              type="submit"
              className="btn btn-rust w-fit px-8 py-3 text-base"
              disabled={creating || topic.trim().length < 2 || wrongLimit}
            >
              {creating && created === null
                ? "Création…"
                : claudeApp
                  ? "Créer et continuer dans Claude"
                  : "Tracer le chemin"}
            </button>
            {!claudeApp && (
              <CostEstimateBox
                format={format}
                level={chapters ? "intermediaire" : "debutant"}
                levelEnd={chapters ? "intermediaire" : "expert"}
                generateAll={generateAll}
                usePapers={usePapers}
              />
            )}
          </div>
          {createError && <ErrorBox message={createError} />}
          {created !== null && (
            <Link href={`/courses/${created}`} className="btn w-fit">
              Ouvrir le cours
            </Link>
          )}
        </form>
      </section>
    </>
  );
}
