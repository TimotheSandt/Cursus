"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import {
  api,
  type AIPick,
  type ExerciseDetail,
  type ExerciseFile,
  type ExerciseFileRole,
  type ExerciseMessage,
  type ExerciseStatus,
} from "@/lib/api";
import {
  codeLanguage,
  fileIcon,
  fileSize,
  SOLUTION_CONFIRM,
  splitFiles,
  STATUSES,
  toolTitle,
} from "@/lib/exercises";
import { uploadAll } from "@/lib/fileDrop";
import { useResource } from "@/lib/useResource";
import { useCourseNav } from "@/lib/navCourse";
import { AIPicker } from "./AIPicker";
import { Markdown } from "./blocks/Markdown";
import { chapterOptions } from "./CourseExercises";
import { ErrorBox } from "./ErrorBox";
import { FileDropZone } from "./FileDropZone";

function message(e: unknown): string {
  return e instanceof Error ? e.message : String(e);
}

const CHAPTER_WAIT_MS = 30_000;
const ANY_FILE_HINT = "Tous formats : énoncé, code (.cpp, .sql, .py…), données, PDF, images · 20 Mo max";

/** Un fichier du dossier : aperçu du texte, téléchargement, suppression. */
function FileRow({
  exerciseId,
  file,
  onDelete,
}: {
  exerciseId: number;
  file: ExerciseFile;
  onDelete?: () => void;
}) {
  const [text, setText] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const toggle = async () => {
    if (text !== null) return setText(null);
    try {
      setText((await api.exerciseFileText(exerciseId, file.id)).text);
    } catch (e) {
      setError(message(e));
    }
  };
  const lang = codeLanguage(file.kind);
  return (
    <li className="grid gap-1" data-testid="exercise-file">
      <div className="flex items-center gap-2 text-sm">
        <span aria-hidden>{fileIcon(file)}</span>
        <span className="min-w-0 flex-1 truncate font-medium" title={file.filename}>
          {file.filename}
        </span>
        <span className="shrink-0 text-xs text-zinc-500">{fileSize(file.size)}</span>
        {file.readable && (
          <button
            type="button"
            className="text-xs text-indigo-600 hover:underline"
            onClick={() => void toggle()}
          >
            {text === null ? "Voir" : "Masquer"}
          </button>
        )}
        <a
          href={api.exerciseFileUrl(exerciseId, file.id)}
          download={file.filename}
          className="text-xs text-indigo-600 hover:underline"
        >
          Télécharger
        </a>
        {onDelete && (
          <button
            type="button"
            className="text-xs text-zinc-500 hover:text-red-600"
            aria-label={`Supprimer ${file.filename}`}
            onClick={onDelete}
          >
            ✕
          </button>
        )}
      </div>
      {error && <ErrorBox message={error} />}
      {text !== null && (
        <pre
          className="max-h-80 overflow-auto rounded-lg bg-zinc-100 p-3 text-xs dark:bg-zinc-900"
          data-language={lang || undefined}
        >
          <code>{text}</code>
        </pre>
      )}
    </li>
  );
}

function FileList({
  exerciseId,
  files,
  empty,
  onDelete,
}: {
  exerciseId: number;
  files: ExerciseFile[];
  empty: string;
  onDelete?: (file: ExerciseFile) => void;
}) {
  if (files.length === 0) return <p className="text-sm text-zinc-500">{empty}</p>;
  return (
    <ul className="grid gap-2">
      {files.map((f) => (
        <FileRow
          key={f.id}
          exerciseId={exerciseId}
          file={f}
          onDelete={onDelete && f.mine ? () => onDelete(f) : undefined}
        />
      ))}
    </ul>
  );
}

/** Messages d'une discussion (la sienne, ou celle qu'un autre a partagée). */
function Conversation({ messages }: { messages: ExerciseMessage[] }) {
  return (
    <>
      {messages.map((m) =>
        m.role === "user" ? (
          <div key={m.id} className="ml-10 grid gap-1 rounded-lg bg-indigo-600 px-3 py-2 text-white">
            {m.solution && <span className="text-xs opacity-80">💡 Solution demandée</span>}
            <p className="whitespace-pre-wrap">{m.content}</p>
          </div>
        ) : (
          <div key={m.id} className="mr-4 grid gap-2 rounded-lg bg-zinc-100 px-4 py-3 dark:bg-zinc-900">
            {m.tools.map((t, i) => (
              <details key={i} className="text-xs text-zinc-500">
                <summary className="cursor-pointer">{toolTitle(t)}</summary>
                {typeof t.args.sql === "string" && (
                  <pre className="mt-1 overflow-auto rounded bg-white p-2 dark:bg-zinc-950">{t.args.sql}</pre>
                )}
                <pre className="mt-1 max-h-60 overflow-auto rounded bg-white p-2 dark:bg-zinc-950">
                  {t.output}
                </pre>
              </details>
            ))}
            {m.solution && <span className="tag tag-sun w-fit text-xs">💡 Solution complète</span>}
            <Markdown gfm>{m.content}</Markdown>
          </div>
        ),
      )}
    </>
  );
}

/** Discussion avec l'assistant de l'exercice. */
function ExerciseChat({
  exercise,
  onChange,
  onSent,
}: {
  exercise: ExerciseDetail;
  onChange: (update: (e: ExerciseDetail | null) => ExerciseDetail) => void;
  /** Après une réponse : l'IA a peut-être trouvé le chapitre de l'exercice. */
  onSent?: () => void;
}) {
  const [draft, setDraft] = useState("");
  const [pending, setPending] = useState<{ text: string; solve: boolean } | null>(null);
  const [offer, setOffer] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [ai, setAI] = useState<AIPick | null>(null);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    end.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [exercise.messages.length, pending]);

  const send = async (content: string, solve = false) => {
    content = content.trim();
    if (!content || pending) return;
    if (solve && !window.confirm(SOLUTION_CONFIRM)) return;
    setPending({ text: content, solve });
    setDraft("");
    setOffer(false);
    setError(null);
    try {
      const reply = await api.exerciseChat(exercise.id, content, solve, ai);
      onChange((e) => {
        const base = e ?? exercise;
        return {
          ...base,
          status: reply.status,
          messages: [...base.messages, reply.question, reply.answer],
          message_count: base.message_count + 2,
        };
      });
      setOffer(reply.offer_solution);
      onSent?.();
    } catch (e) {
      setError(message(e));
      if (!solve) setDraft(content);
    } finally {
      setPending(null);
    }
  };

  const clear = async () => {
    if (!window.confirm("Effacer la discussion de cet exercice ?")) return;
    await api.clearExerciseChat(exercise.id);
    onChange((e) => ({ ...(e ?? exercise), messages: [], message_count: 0 }));
  };

  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void send(draft);
    }
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    void send(draft);
  };

  return (
    <section className="card grid min-w-0 content-start gap-3" aria-labelledby="assistant-exo">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="assistant-exo" className="font-sans text-lg font-bold">
          💬 Assistant
        </h2>
        <AIPicker use="assistant" value={ai} onChange={setAI} disabled={Boolean(pending)} />
      </div>
      <p className="text-sm text-zinc-500">
        Il lit l&apos;énoncé et ton dossier, te conseille et t&apos;aide quand tu bloques. Il ne fait pas
        l&apos;exercice à ta place, sauf si tu demandes la solution.
      </p>
      <div className="grid max-h-[60vh] gap-3 overflow-y-auto" data-testid="exercise-messages">
        {exercise.messages.length === 0 && !pending && (
          <div className="flex flex-wrap gap-2">
            {[
              "Voici mon exercice :",
              "Par où commencer ?",
              "Explique-moi ce qu'on attend",
              "Relis mon travail",
              "Je bloque ici :",
            ].map((q) => (
              <button
                key={q}
                type="button"
                className="rounded-full border border-indigo-300 px-3 py-1.5 text-sm text-indigo-700 hover:bg-indigo-50 dark:border-indigo-800 dark:text-indigo-300 dark:hover:bg-indigo-950"
                onClick={() => (q.endsWith(":") ? setDraft(`${q} `) : void send(q))}
              >
                {q}
              </button>
            ))}
          </div>
        )}
        <Conversation messages={exercise.messages} />
        {pending && (
          <>
            <p className="ml-10 rounded-lg bg-indigo-600 px-3 py-2 whitespace-pre-wrap text-white">
              {pending.text}
            </p>
            <p className="text-sm text-zinc-500">L&apos;assistant réfléchit…</p>
          </>
        )}
        <div ref={end} />
      </div>
      {offer && !pending && (
        <div className="flex flex-wrap items-center gap-2 rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm dark:border-amber-700 dark:bg-amber-950/40">
          <span className="flex-1">Tu veux vraiment la solution complète ?</span>
          <button
            type="button"
            className="btn btn-ghost btn-sm"
            onClick={() => void send("Montre-moi la solution complète, expliquée.", true)}
          >
            Oui, montre-la
          </button>
          <button
            type="button"
            className="text-xs text-zinc-500 hover:underline"
            onClick={() => setOffer(false)}
          >
            Non, je continue
          </button>
        </div>
      )}
      {error && <ErrorBox message={error} />}
      <form onSubmit={submit} className="grid gap-2">
        <textarea
          aria-label="Ton message"
          className="input min-h-20"
          placeholder="Ta question, ce que tu as essayé, où tu bloques… (Entrée pour envoyer, Maj+Entrée pour aller à la ligne)"
          value={draft}
          maxLength={8000}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={onKey}
        />
        <div className="flex flex-wrap items-center gap-2">
          <button type="submit" className="btn btn-rust btn-sm" disabled={Boolean(pending) || !draft.trim()}>
            Envoyer
          </button>
          <button
            type="button"
            className="btn btn-ghost btn-sm"
            disabled={Boolean(pending)}
            title="L'assistant donne la solution complète, expliquée (après confirmation)."
            onClick={() => void send(draft.trim() || "Montre-moi la solution complète, expliquée.", true)}
          >
            💡 Voir la solution
          </button>
          {exercise.messages.length > 0 && (
            <button
              type="button"
              onClick={() => void clear()}
              className="ml-auto text-xs text-zinc-500 hover:underline"
            >
              Effacer la discussion
            </button>
          )}
        </div>
      </form>
    </section>
  );
}

/** Partage à part : montrer sa discussion, son travail et son avancement. */
function ExerciseShare({
  exercise,
  onChange,
}: {
  exercise: ExerciseDetail;
  onChange: (e: ExerciseDetail) => void;
}) {
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const run = async (action: () => Promise<ExerciseDetail>) => {
    setBusy(true);
    setError(null);
    try {
      onChange(await action());
      setEmail("");
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <details className="rounded-xl border border-zinc-200 p-4 text-sm dark:border-zinc-800">
      <summary className="cursor-pointer font-semibold">
        Partager mon travail{exercise.shared_with.length > 0 && ` · ${exercise.shared_with.length}`}
      </summary>
      <div className="mt-3 grid gap-2">
        <p className="text-zinc-500">
          Montre ta discussion avec l&apos;assistant, tes fichiers de travail et ton avancement à une personne
          qui a déjà le cours. Partager le cours ne les montre jamais.
        </p>
        <form
          className="flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (email.trim()) void run(() => api.shareExercise(exercise.id, email.trim()));
          }}
        >
          <input
            type="email"
            className="input flex-1"
            aria-label="E-mail de la personne"
            placeholder="e-mail du compte"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
          <button type="submit" className="btn btn-ghost btn-sm" disabled={busy || !email.trim()}>
            Partager
          </button>
        </form>
        {error && <ErrorBox message={error} />}
        {exercise.shared_with.length > 0 && (
          <ul className="grid gap-1">
            {exercise.shared_with.map((p) => (
              <li key={p.id} className="flex items-center gap-2">
                <span className="flex-1 truncate">{p.email}</span>
                <button
                  type="button"
                  className="text-xs text-zinc-500 hover:text-red-600"
                  disabled={busy}
                  onClick={() => void run(() => api.unshareExercise(exercise.id, p.id))}
                >
                  Retirer
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </details>
  );
}

/** Travail qu'une autre personne m'a partagé sur cet exercice (lecture seule). */
function SharedWorkView({ exerciseId, ownerId }: { exerciseId: number; ownerId: number }) {
  const { data, error, reload } = useResource(
    useCallback(() => api.sharedWork(exerciseId, ownerId), [exerciseId, ownerId]),
  );
  if (error) return <ErrorBox message={error} onRetry={reload} />;
  if (!data) return <p className="text-sm text-zinc-500">Chargement…</p>;
  const { work } = splitFiles(data.files);
  const status = STATUSES.find((s) => s.value === data.status) ?? STATUSES[0];
  return (
    <div className="grid gap-3" data-testid="shared-work">
      <p className="text-sm">
        <span className={`tag ${status.tag}`}>
          {status.icon} {status.label}
        </span>
      </p>
      <FileList exerciseId={exerciseId} files={work} empty="Aucun fichier de travail." />
      <div className="grid gap-3">
        {data.messages.length === 0 ? (
          <p className="text-sm text-zinc-500">Pas encore de discussion.</p>
        ) : (
          <Conversation messages={data.messages} />
        )}
      </div>
    </div>
  );
}

/** Page d'un exercice : énoncé, dossier de fichiers, avancement, assistant, partage. */
export function ExerciseView() {
  const params = useParams<{ id: string; exerciseId: string }>();
  const courseId = Number(params.id);
  const exerciseId = Number(params.exerciseId);
  const router = useRouter();
  const {
    data: exercise,
    error,
    reload,
    setData,
  } = useResource(useCallback(() => api.getExercise(exerciseId), [exerciseId]));
  const { data: course } = useResource(useCallback(() => api.getCourse(courseId), [courseId]));
  useCourseNav(course);
  const { data: siblings } = useResource(useCallback(() => api.listExercises(courseId), [courseId]));
  const [roleChoice, setRole] = useState<ExerciseFileRole | null>(null);
  const [uploading, setUploading] = useState<string | null>(null);
  const [fileErrors, setFileErrors] = useState<string[]>([]);
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState("");
  const [statement, setStatement] = useState("");
  const [chapter, setChapter] = useState("");
  const [follows, setFollows] = useState("");
  const [actionError, setActionError] = useState<string | null>(null);
  const [viewing, setViewing] = useState<number | null>(null);
  // Attente du chapitre cherché par l'IA : relu toutes les 3 s, 30 s au plus, jusqu'à ce
  // qu'il change ; une seule attente à la fois (un nouvel envoi la relance).
  const [watch, setWatch] = useState<{ since: number; from: number | null } | null>(null);
  useEffect(() => {
    if (!watch) return;
    const timer = window.setInterval(() => {
      if (Date.now() - watch.since > CHAPTER_WAIT_MS) {
        window.clearInterval(timer);
        return;
      }
      void api
        .getExercise(exerciseId)
        .then((fresh) => {
          if (fresh.module_id === watch.from && fresh.module_auto) return;
          window.clearInterval(timer);
          setData((e) => (e ? { ...e, module_id: fresh.module_id, module_auto: fresh.module_auto } : fresh));
        })
        .catch(() => undefined);
    }, 3000);
    return () => window.clearInterval(timer);
  }, [watch, exerciseId, setData]);

  if (error) return <ErrorBox message={error} onRetry={reload} />;
  if (!exercise) return <p className="text-zinc-500">Chargement…</p>;

  const { subject, work } = splitFiles(exercise.files);
  const chapters = course ? chapterOptions(course) : [];
  const chapterLabel = chapters.find((c) => c.id === exercise.module_id)?.label;
  // Premier fichier d'un exercice tout neuf : c'est en général le sujet.
  const role: ExerciseFileRole = roleChoice ?? (exercise.mine && subject.length === 0 ? "sujet" : "travail");

  /** Le chapitre est trouvé par l'IA en arrière-plan : on le relit un moment (effet plus haut). */
  const refreshChapter = () => {
    if (exercise.mine && exercise.module_auto) setWatch({ since: Date.now(), from: exercise.module_id });
  };
  const previous = siblings?.find((s) => s.id === exercise.follows_id);

  const upload = async (files: File[]) => {
    setFileErrors([]);
    const target: ExerciseFileRole = exercise.mine ? role : "travail";
    const { uploaded, errors } = await uploadAll(
      files,
      (f) => api.uploadExerciseFile(exercise.id, f, target),
      setUploading,
    );
    setUploading(null);
    setFileErrors(errors);
    if (uploaded.length) refreshChapter();
    if (uploaded.length)
      setData((e) => {
        const base = e ?? exercise;
        return {
          ...base,
          files: [...base.files, ...uploaded],
          status: base.status === "a_faire" ? "en_cours" : base.status,
        };
      });
  };

  const removeFile = async (file: ExerciseFile) => {
    if (!window.confirm(`Supprimer ${file.filename} ?`)) return;
    try {
      await api.deleteExerciseFile(exercise.id, file.id);
      setData((e) => {
        const base = e ?? exercise;
        return { ...base, files: base.files.filter((f) => f.id !== file.id) };
      });
    } catch (e) {
      setActionError(message(e));
    }
  };

  const changeStatus = async (status: ExerciseStatus) => {
    try {
      setData(await api.setExerciseStatus(exercise.id, status));
    } catch (e) {
      setActionError(message(e));
    }
  };

  const startEdit = () => {
    setTitle(exercise.title);
    setStatement(exercise.statement);
    // "" : laissé à l'IA (le chapitre qu'elle a trouvé reste tant qu'on n'en choisit pas un).
    setChapter(!exercise.module_auto && exercise.module_id ? String(exercise.module_id) : "");
    setFollows(exercise.follows_id ? String(exercise.follows_id) : "");
    setEditing(true);
  };
  const saveEdit = async (e: FormEvent) => {
    e.preventDefault();
    try {
      const byHand = chapter ? Number(chapter) : null;
      setData(
        await api.updateExercise(exercise.id, {
          title: title.trim(),
          statement,
          // Laissé à l'IA : on n'envoie rien, sauf pour revenir d'un choix fait à la main.
          ...(byHand !== null || !exercise.module_auto ? { module_id: byHand } : {}),
          follows_id: follows ? Number(follows) : null,
        }),
      );
      refreshChapter();
      setEditing(false);
      setActionError(null);
    } catch (err) {
      setActionError(message(err));
    }
  };
  const remove = async () => {
    if (!window.confirm("Supprimer cet exercice, ses fichiers et les discussions ?")) return;
    try {
      await api.deleteExercise(exercise.id);
      router.push(`/courses/${courseId}`);
    } catch (e) {
      setActionError(message(e));
    }
  };

  return (
    <div className="grid gap-6">
      <header className="grid gap-2">
        <Link href={`/courses/${courseId}`} className="w-fit text-sm text-indigo-600 hover:underline">
          ← {course?.title ?? "Le cours"}
        </Link>
        <p className="eyebrow">Exercice{!exercise.mine && " · donné avec le cours"}</p>
        <h1 className="text-3xl font-bold tracking-tight">{exercise.title}</h1>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <div role="radiogroup" aria-label="Avancement" className="flex gap-1">
            {STATUSES.map((s) => (
              <button
                key={s.value}
                type="button"
                role="radio"
                aria-checked={exercise.status === s.value}
                onClick={() => void changeStatus(s.value)}
                className={`tag cursor-pointer ${exercise.status === s.value ? `${s.tag || ""} font-bold` : "opacity-60"}`}
              >
                {s.icon} {s.label}
              </button>
            ))}
          </div>
          {chapterLabel ? (
            <span className="text-zinc-500" data-testid="exercise-chapter">
              · 📖 {chapterLabel}
              {exercise.module_auto && <span className="text-xs"> (trouvé par l&apos;IA)</span>}
            </span>
          ) : (
            exercise.mine &&
            chapters.length > 0 && (
              <span className="text-xs text-zinc-500" data-testid="exercise-chapter">
                · 📖 L&apos;IA trouvera le chapitre dès que l&apos;exercice dira de quoi il parle
              </span>
            )
          )}
          {previous && (
            <span className="text-zinc-500">
              · suite de{" "}
              <Link
                href={`/courses/${courseId}/exercices/${previous.id}`}
                className="text-indigo-600 hover:underline"
              >
                {previous.title}
              </Link>
            </span>
          )}
        </div>
        {actionError && <ErrorBox message={actionError} />}
      </header>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <div className="grid min-w-0 grid-cols-1 content-start gap-4">
          <section className="card grid gap-2" aria-labelledby="enonce">
            <div className="flex items-center justify-between gap-2">
              <h2 id="enonce" className="font-sans text-lg font-bold">
                Énoncé
              </h2>
              {exercise.mine && !editing && (
                <button type="button" className="text-xs text-indigo-600 hover:underline" onClick={startEdit}>
                  Modifier
                </button>
              )}
            </div>
            {editing ? (
              <form className="grid gap-2" onSubmit={saveEdit}>
                <input
                  className="input"
                  aria-label="Titre de l'exercice"
                  value={title}
                  maxLength={200}
                  onChange={(e) => setTitle(e.target.value)}
                />
                <textarea
                  className="input min-h-32"
                  aria-label="Énoncé"
                  value={statement}
                  maxLength={20000}
                  onChange={(e) => setStatement(e.target.value)}
                />
                <div className="flex flex-wrap gap-2">
                  {chapters.length > 0 && (
                    <select
                      className="input py-1 text-sm"
                      aria-label="Chapitre lié"
                      value={chapter}
                      onChange={(e) => setChapter(e.target.value)}
                    >
                      <option value="">
                        Chapitre : trouvé par l&apos;IA
                        {exercise.module_auto && chapterLabel ? ` (${chapterLabel})` : ""}
                      </option>
                      {chapters.map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.label}
                        </option>
                      ))}
                    </select>
                  )}
                  <select
                    className="input py-1 text-sm"
                    aria-label="Suite de l'exercice"
                    value={follows}
                    onChange={(e) => setFollows(e.target.value)}
                  >
                    <option value="">Suite de : aucun</option>
                    {(siblings ?? [])
                      .filter((s) => s.id !== exercise.id)
                      .map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.title}
                        </option>
                      ))}
                  </select>
                </div>
                <div className="flex gap-2">
                  <button type="submit" className="btn btn-rust btn-sm" disabled={!title.trim()}>
                    Enregistrer
                  </button>
                  <button type="button" className="btn btn-ghost btn-sm" onClick={() => setEditing(false)}>
                    Annuler
                  </button>
                  <button
                    type="button"
                    className="ml-auto text-xs text-red-600 hover:underline"
                    onClick={remove}
                  >
                    Supprimer l&apos;exercice
                  </button>
                </div>
              </form>
            ) : exercise.statement ? (
              <Markdown gfm>{exercise.statement}</Markdown>
            ) : exercise.mine ? (
              <div className="grid gap-2 text-sm text-zinc-500">
                <p>
                  Pas encore d&apos;énoncé. Écris-le, dépose le sujet dans le dossier, ou parle directement de
                  ton exercice à l&apos;assistant : tout est facultatif.
                </p>
                <button type="button" className="btn btn-ghost btn-sm w-fit" onClick={startEdit}>
                  ✏️ Écrire l&apos;énoncé
                </button>
              </div>
            ) : (
              <p className="text-sm text-zinc-500">
                Pas d&apos;énoncé écrit : il est sans doute dans les fichiers du sujet.
              </p>
            )}
          </section>

          <section className="card grid gap-3" aria-labelledby="dossier">
            <h2 id="dossier" className="font-sans text-lg font-bold">
              📁 Dossier de l&apos;exercice
            </h2>
            <div className="grid gap-1">
              <h3 className="text-sm font-semibold">Sujet</h3>
              <FileList
                exerciseId={exercise.id}
                files={subject}
                empty="Aucun fichier de sujet."
                onDelete={exercise.mine ? (f) => void removeFile(f) : undefined}
              />
            </div>
            <div className="grid gap-1">
              <h3 className="text-sm font-semibold">Mon travail</h3>
              <FileList
                exerciseId={exercise.id}
                files={work}
                empty="Dépose ici ce que tu as fait : l'assistant pourra le relire."
                onDelete={(f) => void removeFile(f)}
              />
            </div>
            {exercise.mine && (
              <div role="radiogroup" aria-label="Ajouter au" className="flex items-center gap-2 text-sm">
                <span className="text-zinc-500">Ajouter au :</span>
                {(
                  [
                    ["sujet", "Sujet (partagé avec le cours)"],
                    ["travail", "Mon travail"],
                  ] as const
                ).map(([value, label]) => (
                  <button
                    key={value}
                    type="button"
                    role="radio"
                    aria-checked={role === value}
                    className={`tag cursor-pointer ${role === value ? "tag-sun font-bold" : ""}`}
                    onClick={() => setRole(value)}
                  >
                    {label}
                  </button>
                ))}
              </div>
            )}
            <FileDropZone
              compact
              onFiles={(files) => void upload(files)}
              busy={uploading}
              accept=""
              hint={ANY_FILE_HINT}
              inputLabel="Ajouter des fichiers à l'exercice"
              label={
                exercise.mine && role === "sujet"
                  ? "Glisse le sujet ici ou clique pour choisir"
                  : "Glisse ton travail ici ou clique pour choisir"
              }
            />
            {fileErrors.map((e) => (
              <ErrorBox key={e} message={e} />
            ))}
          </section>

          <ExerciseShare exercise={exercise} onChange={setData} />

          {exercise.shared_by.length > 0 && (
            <section className="card grid gap-2" aria-labelledby="partages">
              <h2 id="partages" className="font-sans text-base font-bold">
                Travail partagé avec toi
              </h2>
              <div className="flex flex-wrap gap-2">
                {exercise.shared_by.map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    className={`tag cursor-pointer ${viewing === p.id ? "tag-sun font-bold" : ""}`}
                    onClick={() => setViewing(viewing === p.id ? null : p.id)}
                  >
                    {p.email}
                  </button>
                ))}
              </div>
              {viewing !== null && <SharedWorkView exerciseId={exercise.id} ownerId={viewing} />}
            </section>
          )}
        </div>

        <ExerciseChat exercise={exercise} onChange={setData} onSent={refreshChapter} />
      </div>
    </div>
  );
}
