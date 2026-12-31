"use client";

import Link from "next/link";
import { useCallback, useRef, useState } from "react";
import { api } from "@/lib/api";
import {
  DAILY_SIZE,
  dayText,
  deadlineText,
  type Draft,
  draftOf,
  type Editor,
  type EditorQuestion,
  emptyDraft,
  JOB_TEXT,
  moved,
  progressText,
  toFill,
} from "@/lib/editor";
import { usePolling, useResource } from "@/lib/useResource";
import { useAuth } from "./AuthProvider";
import { EditorAsk, EditorSearch } from "./EditorSources";
import { EditorQuestionCard, SmallButton } from "./EditorQuestionCard";
import { EditorQuestionForm } from "./EditorQuestionForm";
import { ErrorBox } from "./ErrorBox";

type Tab = "daily" | "bank";
type Source = "ask" | "search";
/** Question ouverte dans le formulaire ; `replace` : celle dont elle prend la place. */
type Opened = { draft: Draft; edits?: number; replace?: number };

/** Atelier des rédacteurs (ADM-10) : le serveur vérifie lui aussi le rôle. */
export function CultureEditor() {
  const { user } = useAuth();
  if (!user?.quiz_editor) return <ErrorBox message="Cette page est réservée aux rédacteurs de quiz." />;
  return <Workshop />;
}

function Workshop() {
  const { data, error, reload, setData } = useResource(useCallback(() => api.getEditor(), []));
  const [tab, setTab] = useState<Tab>("daily");
  const [opened, setOpened] = useState<Opened | null>(null);
  const [source, setSource] = useState<Source | null>(null);
  const [replacing, setReplacing] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const panel = useRef<HTMLElement>(null);
  const job = data?.job ?? null;
  const running = job?.status === "running";
  usePolling(running, reload);

  if (!data) return error ? <ErrorBox message={error} onRetry={reload} /> : <p>Chargement…</p>;

  const act = async (action: () => Promise<Editor | void>) => {
    setBusy(true);
    setActionError(null);
    try {
      const next = await action();
      if (next) setData(next);
      else reload();
      return true;
    } catch (e) {
      setActionError(e instanceof Error ? e.message : String(e));
      reload(); // le défi a pu changer
      return false;
    } finally {
      setBusy(false);
    }
  };

  const saved = job?.kind === "save" && job.status !== "running" && !job.draft;
  // Le formulaire que l'IA a rempli, corrigé ou refusé passe avant celui qu'on avait ouvert.
  const form: Opened | null = saved
    ? null
    : job?.draft
      ? { ...opened, draft: job.draft, edits: job.edits ?? undefined }
      : opened;
  const inDaily = data.questions.find((q) => q.id === replacing);
  const locked = busy || running;

  const open = (next: Opened | null) => {
    setOpened(next);
    setSource(null);
    if (job && !running) void act(() => api.forgetEditorJob());
  };
  // La liste est longue : sans ça, le formulaire s'ouvre plus haut, hors de l'écran.
  const reveal = () => panel.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  const show = (next: Source) => {
    open(null);
    setSource(next);
  };
  const place = async (ids: number[]) => {
    const done = await act(() =>
      api.addToDaily({ day: data.day, question_ids: ids, ...(inDaily && { replace: inDaily.id }) }),
    );
    if (done) setReplacing(null);
  };
  const ids = data.questions.map((q) => q.id);
  const arrange = (next: number[]) =>
    void act(() => api.arrangeDaily({ day: data.day, before: ids, question_ids: next }));

  const formView = form && (
    <EditorQuestionForm
      // Remonté quand l'IA rend sa copie : le formulaire repart de ce qu'elle a renvoyé.
      key={`${form.edits ?? "new"}/${job?.draft ? `${job.kind}/${job.status}` : ""}`}
      initial={form.draft}
      editing={form.edits !== undefined}
      forDaily={tab === "daily"}
      hasAi={data.has_ai}
      busy={locked}
      onCancel={() => {
        setReplacing(null);
        open(null);
      }}
      onAssist={(kind, draft) => void act(() => api.assistQuestion({ kind, draft, edits: form.edits }))}
      onSave={async (draft) => {
        const replace = form.replace ?? (form.edits && ids.includes(form.edits) ? form.edits : undefined);
        const started = await act(() =>
          api.saveQuestion({
            draft,
            edits: form.edits,
            ...(tab === "daily" && { day: data.day, replace }),
          }),
        );
        if (started) setReplacing(null);
      }}
    />
  );
  const status = (
    <JobStatus
      data={data}
      saved={saved}
      forDaily={tab === "daily"}
      onClose={() => open(null)}
      hidden={!job || (job.status === "done" && !!job.draft && !job.error)}
    />
  );

  return (
    <>
      <header className="grid gap-2">
        <Link href="/culture" className="text-sm font-semibold text-indigo-600 dark:text-indigo-300">
          ← Culture G
        </Link>
        <h1 className="text-4xl font-bold">Rédaction</h1>
        <p className="text-zinc-500">
          Prépare le prochain défi et écris tes propres questions. L&apos;IA vérifie chaque question avant
          qu&apos;elle soit jouée.
        </p>
      </header>
      <div role="group" aria-label="Rubriques" className="-mt-4 flex flex-wrap gap-1">
        {(
          [
            ["daily", "Prochain défi"],
            ["bank", "Mes questions"],
          ] as const
        ).map(([key, label]) => (
          <button
            key={key}
            type="button"
            aria-pressed={tab === key}
            disabled={running}
            onClick={() => {
              setTab(key);
              setReplacing(null);
              open(null);
            }}
            className={`rounded-xl px-4 py-2 font-semibold ${
              tab === key ? "bg-[var(--navy)] text-white" : "text-zinc-500 hover:bg-[var(--soft)]"
            }`}
          >
            {label}
          </button>
        ))}
      </div>
      {actionError && <ErrorBox message={actionError} />}
      {!data.has_ai && (
        <p className="text-sm text-zinc-500">
          Sans IA, tu peux seulement choisir des questions déjà dans la banque.{" "}
          <Link href="/settings" className="underline">
            Ajouter une IA
          </Link>
        </p>
      )}

      {tab === "bank" ? (
        <section ref={panel} className="grid scroll-mt-24 gap-6" aria-label="Mes questions">
          {status}
          {formView || (
            <button
              type="button"
              className="btn w-fit"
              disabled={locked || !data.has_ai}
              onClick={() => open({ draft: emptyDraft() })}
            >
              ✍️ Écrire une question pour la banque
            </button>
          )}
          <EditorSearch
            key={saved ? "saved" : "list"}
            mine
            action={(q) =>
              q.editable && (
                <SmallButton
                  disabled={locked || !data.has_ai}
                  onClick={() => {
                    open({ draft: draftOf(q), edits: q.id });
                    reveal();
                  }}
                >
                  Modifier
                </SmallButton>
              )
            }
          />
        </section>
      ) : (
        <div className="grid items-start gap-6 lg:grid-cols-2">
          <Daily
            data={data}
            locked={locked}
            replacing={replacing}
            onArrange={arrange}
            onDraw={() => void act(() => api.drawDaily(data.day))}
            onReplace={(q) => {
              setReplacing(q.id === replacing ? null : q.id);
              if (q.id !== replacing) reveal();
            }}
            onEdit={(q) => {
              open({ draft: draftOf(q), edits: q.id, replace: q.id });
              reveal();
            }}
          />
          <section ref={panel} className="grid min-w-0 scroll-mt-24 gap-4" aria-label="Ajouter des questions">
            {inDaily && (
              <p className="panel-ok" role="status">
                Choisis ou écris la question qui remplacera « {inDaily.question} ».
              </p>
            )}
            {status}
            {formView || (
              <>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    className="btn"
                    disabled={locked || !data.has_ai || (ids.length >= DAILY_SIZE && !inDaily)}
                    onClick={() => open({ draft: emptyDraft(), replace: inDaily?.id })}
                  >
                    ✍️ Écrire une question
                  </button>
                  <button
                    type="button"
                    className="btn btn-ghost"
                    aria-pressed={source === "ask"}
                    disabled={locked || !data.has_ai}
                    onClick={() => show("ask")}
                  >
                    🤖 Demander à l&apos;IA
                  </button>
                  <button
                    type="button"
                    className="btn btn-ghost"
                    aria-pressed={source === "search"}
                    disabled={locked}
                    onClick={() => show("search")}
                  >
                    🔎 Chercher dans la banque
                  </button>
                </div>
                {ids.length >= DAILY_SIZE && !inDaily && (
                  <p className="text-sm text-zinc-500">
                    Le défi a ses 10 questions : clique sur « Remplacer » ou « Retirer » pour en changer une.
                  </p>
                )}
                {source === "ask" && !running && (
                  <EditorAsk
                    cost={data}
                    busy={busy}
                    onAsk={async (request) => {
                      if (await act(() => api.askEditorQuestions(request))) setSource(null);
                    }}
                  />
                )}
                {source === "search" && (
                  <EditorSearch
                    action={(q) => (
                      <PlaceButton
                        question={q}
                        ids={ids}
                        replace={!!inDaily}
                        disabled={locked}
                        place={place}
                      />
                    )}
                  />
                )}
                {job?.kind === "write" && job.status === "done" && source === null && (
                  <Proposals
                    data={data}
                    proposed={job.questions}
                    replacing={!!inDaily}
                    disabled={locked}
                    place={place}
                  />
                )}
              </>
            )}
          </section>
        </div>
      )}
    </>
  );
}

function PlaceButton({
  question: q,
  ids,
  replace,
  disabled,
  place,
}: {
  question: EditorQuestion;
  ids: number[];
  replace: boolean;
  disabled: boolean;
  place: (ids: number[]) => Promise<void>;
}) {
  if (ids.includes(q.id)) return <span className="tag tag-moss">dans le défi</span>;
  return (
    <SmallButton
      disabled={disabled || (ids.length >= DAILY_SIZE && !replace)}
      onClick={() => void place([q.id])}
    >
      {replace ? "Mettre à la place" : "Mettre dans le défi"}
    </SmallButton>
  );
}

/** Ce que fait l'IA, ou comment son dernier travail a fini. */
function JobStatus({
  data,
  saved,
  forDaily,
  hidden,
  onClose,
}: {
  data: Editor;
  saved: boolean;
  forDaily: boolean;
  hidden: boolean;
  onClose: () => void;
}) {
  const { job } = data;
  if (!job || hidden) return null;
  if (job.status === "running")
    return (
      <p className="panel-ok" role="status">
        <strong>{JOB_TEXT[job.kind]}</strong> Tu peux quitter la page, le travail continue.
      </p>
    );
  if (job.error)
    return (
      <div className="grid gap-2" role="alert">
        <div className="panel-ko">
          {job.kind === "save" && job.draft ? "Question pas enregistrée. " : ""}
          {job.error}
        </div>
        {!job.draft && (
          <button type="button" className="btn btn-ghost btn-sm w-fit" onClick={onClose}>
            OK
          </button>
        )}
      </div>
    );
  if (!saved) return null;
  const [q] = job.questions;
  return (
    <div className="panel-ok flex flex-wrap items-center justify-between gap-3" role="status">
      <span className="min-w-0">
        <strong>Vérifiée et enregistrée{forDaily ? " dans le défi" : " dans la banque"}.</strong>{" "}
        {q?.subject && `Catégorie : ${q.subject}. `}
        {q?.human && "Les joueurs verront qu'elle est écrite par un humain."}
      </span>
      <button type="button" className="btn btn-ghost btn-sm" onClick={onClose}>
        OK
      </button>
    </div>
  );
}

function Daily({
  data,
  locked,
  replacing,
  onArrange,
  onDraw,
  onReplace,
  onEdit,
}: {
  data: Editor;
  locked: boolean;
  replacing: number | null;
  onArrange: (ids: number[]) => void;
  onDraw: () => void;
  onReplace: (q: EditorQuestion) => void;
  onEdit: (q: EditorQuestion) => void;
}) {
  const [now] = useState(() => new Date());
  const { questions } = data;
  const ids = questions.map((q) => q.id);
  return (
    <section className="card grid min-w-0 gap-4" aria-labelledby="defi">
      <div className="grid gap-1">
        <h2 id="defi" className="text-2xl font-bold">
          🏆 Défi du {dayText(data.day)}
        </h2>
        <p>{progressText(questions.length)}</p>
        <p className="text-sm text-zinc-500">{deadlineText(data.opens_at, now)}</p>
        {questions.length > 0 && (
          <p className="text-sm text-zinc-500">
            Tu en connais les réponses : tu pourras le jouer, mais hors classement.
          </p>
        )}
      </div>
      {questions.length > 0 && (
        <ol className="grid gap-3">
          {questions.map((q, i) => (
            <li
              key={q.id}
              className={`rounded-xl border-2 p-3 ${
                q.id === replacing ? "border-indigo-500" : "border-zinc-200 dark:border-zinc-800"
              }`}
            >
              <EditorQuestionCard question={q} number={i + 1}>
                <SmallButton
                  label={`Monter la question ${i + 1}`}
                  disabled={locked || i === 0}
                  onClick={() => onArrange(moved(ids, i, -1))}
                >
                  ↑
                </SmallButton>
                <SmallButton
                  label={`Descendre la question ${i + 1}`}
                  disabled={locked || i === ids.length - 1}
                  onClick={() => onArrange(moved(ids, i, 1))}
                >
                  ↓
                </SmallButton>
                <SmallButton disabled={locked || !data.has_ai} onClick={() => onEdit(q)}>
                  Modifier
                </SmallButton>
                <SmallButton disabled={locked} pressed={q.id === replacing} onClick={() => onReplace(q)}>
                  {q.id === replacing ? "Annuler" : "Remplacer"}
                </SmallButton>
                <SmallButton disabled={locked} onClick={() => onArrange(ids.filter((x) => x !== q.id))}>
                  Retirer
                </SmallButton>
              </EditorQuestionCard>
            </li>
          ))}
        </ol>
      )}
      <div className="flex flex-wrap gap-2">
        {questions.length < DAILY_SIZE && (
          <button type="button" className="btn btn-ghost" disabled={locked} onClick={onDraw}>
            🎲 {questions.length === 0 ? "Tirer 10 questions" : "Tirer celles qui manquent"}
          </button>
        )}
        {questions.length > 0 && (
          <button
            type="button"
            className="btn btn-ghost"
            disabled={locked}
            onClick={() => {
              if (window.confirm("Vider le défi ? Les questions restent dans la banque.")) onArrange([]);
            }}
          >
            Tout retirer
          </button>
        )}
      </div>
    </section>
  );
}

/** Questions que l'IA vient d'écrire : on choisit celles du défi. */
function Proposals({
  data,
  proposed,
  replacing,
  disabled,
  place,
}: {
  data: Editor;
  proposed: EditorQuestion[];
  replacing: boolean;
  disabled: boolean;
  place: (ids: number[]) => Promise<void>;
}) {
  const ids = data.questions.map((q) => q.id);
  const fill = toFill(data.questions, proposed);
  return (
    <section className="grid gap-3" aria-labelledby="proposees">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="proposees" className="text-xl font-bold">
          {proposed.length} question{proposed.length > 1 ? "s" : ""} proposée{proposed.length > 1 ? "s" : ""}
        </h2>
        {fill.length > 1 && !replacing && (
          <button type="button" className="btn btn-sm" disabled={disabled} onClick={() => void place(fill)}>
            En mettre {fill.length} dans le défi
          </button>
        )}
      </div>
      <p className="text-sm text-zinc-500">
        Déjà vérifiées et dans la banque : celles que tu ne prends pas serviront aux autres parties.
      </p>
      <ul className="grid gap-3">
        {proposed.map((q) => (
          <li key={q.id} className="card !p-4">
            <EditorQuestionCard question={q}>
              <PlaceButton question={q} ids={ids} replace={replacing} disabled={disabled} place={place} />
            </EditorQuestionCard>
          </li>
        ))}
      </ul>
    </section>
  );
}
