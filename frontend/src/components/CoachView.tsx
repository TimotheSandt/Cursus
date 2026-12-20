"use client";

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import {
  api,
  type CoachPace,
  type CoachResult,
  type CoachSession,
  type CoachSummary,
  type Course,
  type MemoryNote,
} from "@/lib/api";
import {
  exerciseIndexes,
  exercisePrompt,
  isExercise,
  PACES,
  resultsAfter,
  scoreText,
  userTurnText,
  waitingTurn,
} from "@/lib/coach";
import { NOTE_LABELS } from "@/lib/profile";
import { useResource } from "@/lib/useResource";
import { BlockView } from "./blocks/BlockView";
import { Markdown } from "./blocks/Markdown";
import { ErrorBox } from "./ErrorBox";

function message(e: unknown): string {
  return e instanceof Error ? e.message : String(e);
}

function PacePicker({ value, onChange }: { value: CoachPace; onChange: (pace: CoachPace) => void }) {
  return (
    <div role="radiogroup" aria-label="Rythme" className="flex flex-wrap gap-2">
      {PACES.map((p) => (
        <button
          key={p.value}
          type="button"
          role="radio"
          aria-checked={value === p.value}
          title={p.hint}
          onClick={() => onChange(p.value)}
          className={`tag cursor-pointer ${value === p.value ? "tag-sun font-bold" : ""}`}
        >
          {p.label}
        </button>
      ))}
    </div>
  );
}

/** Choix de ce qu'on révise, du rythme et de l'objectif ; séances précédentes à reprendre. */
function StartPanel({
  course,
  sessions,
  onOpen,
  onDeleted,
}: {
  course: Course;
  sessions: CoachSummary[];
  onOpen: (session: CoachSession) => void;
  onDeleted: () => void;
}) {
  const searchParams = useSearchParams();
  const ready = course.levels.filter((lv) => lv.status === "ready");
  const asked = Number(searchParams.get("niveau"));
  const [levelId, setLevelId] = useState<number | null>(ready.some((lv) => lv.id === asked) ? asked : null);
  const [pace, setPace] = useState<CoachPace>("normal");
  const [goal, setGoal] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const start = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const reply = await api.startCoach(course.id, { level_id: levelId, pace, goal });
      onOpen(reply.session);
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  };

  const open = async (id: number) => {
    setError(null);
    try {
      onOpen(await api.getCoach(id));
    } catch (err) {
      setError(message(err));
    }
  };

  const remove = async (id: number) => {
    if (!window.confirm("Supprimer cette séance ?")) return;
    try {
      await api.deleteCoach(id);
      onDeleted();
    } catch (err) {
      setError(message(err));
    }
  };

  return (
    <div className="grid gap-6">
      <form onSubmit={start} className="card grid gap-4">
        <h2 className="text-xl font-bold">Nouvelle séance</h2>
        <label className="grid gap-1 text-sm">
          <span className="font-semibold">Quoi réviser</span>
          <select
            className="input"
            value={levelId ?? ""}
            onChange={(e) => setLevelId(e.target.value ? Number(e.target.value) : null)}
          >
            <option value="">Tout le cours</option>
            {ready.map((lv) => (
              <option key={lv.id} value={lv.id}>
                {lv.title}
              </option>
            ))}
          </select>
        </label>
        <div className="grid gap-1 text-sm">
          <span className="font-semibold">Rythme</span>
          <PacePicker value={pace} onChange={setPace} />
          <span className="text-zinc-500">
            {PACES.find((p) => p.value === pace)?.hint}. Tu peux en changer en route.
          </span>
        </div>
        <label className="grid gap-1 text-sm">
          <span className="font-semibold">Ce que tu veux travailler (facultatif)</span>
          <input
            className="input"
            value={goal}
            maxLength={1000}
            onChange={(e) => setGoal(e.target.value)}
            placeholder="Ex. : examen jeudi, je bloque sur les exercices de calcul"
          />
        </label>
        <button type="submit" className="btn btn-rust w-fit" disabled={busy}>
          {busy ? "L'assistant prépare la séance…" : "Commencer la révision"}
        </button>
        {error && <ErrorBox message={error} />}
      </form>

      {sessions.length > 0 && (
        <section className="grid gap-2" aria-labelledby="seances">
          <h2 id="seances" className="font-sans text-base font-bold">
            Séances précédentes
          </h2>
          <ul className="grid gap-2">
            {sessions.map((s) => (
              <li key={s.id} className="card flex flex-wrap items-center gap-3 !p-3">
                <div className="grid flex-1 gap-0.5 text-sm">
                  <span className="font-semibold">
                    {s.scope} · {PACES.find((p) => p.value === s.pace)?.label}
                    {s.status === "done" && " · terminée"}
                  </span>
                  <span className="text-zinc-500">
                    {s.covered}/{s.total} leçons revues · {scoreText(s.correct, s.answered)} ·{" "}
                    {new Date(s.updated_at).toLocaleDateString("fr-FR")}
                  </span>
                </div>
                <button type="button" className="btn btn-ghost btn-sm" onClick={() => void open(s.id)}>
                  {s.status === "done" ? "Revoir" : "Reprendre"}
                </button>
                <button
                  type="button"
                  className="text-sm text-zinc-500 hover:underline"
                  onClick={() => void remove(s.id)}
                >
                  Supprimer
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

/** Séance en cours : l'assistant parle, pose des exercices ; l'élève répond et le guide. */
function SessionPanel({ initial, onLeave }: { initial: CoachSession; onLeave: () => void }) {
  const [session, setSession] = useState(initial);
  const [pace, setPace] = useState<CoachPace>(initial.pace);
  const [answers, setAnswers] = useState<Record<number, CoachResult>>({});
  const [text, setText] = useState("");
  const [pending, setPending] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [remembered, setRemembered] = useState<MemoryNote[]>([]);
  const end = useRef<HTMLDivElement>(null);
  const waiting = waitingTurn(session);
  const expected = waiting ? exerciseIndexes(waiting.blocks) : [];
  const answeredCount = expected.filter((i) => answers[i]).length;

  useEffect(() => {
    end.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [session.turns.length, pending]);

  const send = async (content: string, finish = false) => {
    if (pending) return;
    const results = expected.flatMap((i) => (answers[i] ? [answers[i]] : []));
    setPending(content || (finish ? "Terminer" : "Continuer"));
    setError(null);
    try {
      const reply = await api.playCoach(session.id, {
        message: content.trim(),
        results,
        pace: pace !== session.pace ? pace : undefined,
        finish,
      });
      setSession(reply.session);
      setAnswers({});
      setText("");
      setRemembered(reply.remembered);
    } catch (e) {
      setError(message(e));
    } finally {
      setPending(null);
    }
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    void send(text);
  };

  const pct = session.total ? Math.round((100 * session.covered) / session.total) : 0;
  const done = session.status === "done";

  return (
    <div className="grid gap-5">
      <div className="card grid gap-2 !p-3 sm:sticky sm:top-20 sm:z-10" aria-label="Avancement de la séance">
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <span className="font-semibold">{session.scope}</span>
          <span className="text-zinc-500">
            {session.covered}/{session.total} leçons revues · {scoreText(session.correct, session.answered)}
          </span>
          <span className="ml-auto">
            <PacePicker value={pace} onChange={setPace} />
          </span>
        </div>
        <div className="bar" aria-hidden>
          <span style={{ width: `${pct}%` }} />
        </div>
        {pace !== session.pace && (
          <p className="text-xs text-zinc-500">Nouveau rythme appliqué dès ta prochaine réponse.</p>
        )}
      </div>

      <div className="grid gap-4" data-testid="coach-turns">
        {session.turns.map((turn, i) => {
          if (turn.role === "user")
            return (
              <p
                key={turn.id}
                className="ml-12 w-fit justify-self-end rounded-lg bg-indigo-600 px-3 py-2 text-white"
              >
                {userTurnText(turn)}
              </p>
            );
          const live = turn === waiting;
          const results = resultsAfter(session.turns, i);
          return (
            <div key={turn.id} className="mr-6 grid gap-3 rounded-lg bg-zinc-100 px-4 py-3 dark:bg-zinc-900">
              <p className="eyebrow">🎓 Assistant de révision</p>
              <Markdown>{turn.content}</Markdown>
              {turn.blocks.map((block, b) =>
                live ? (
                  <div key={b} className="card !p-4">
                    <BlockView
                      block={block}
                      onAnswered={(correct, given) =>
                        isExercise(block) &&
                        setAnswers((a) => ({ ...a, [b]: { index: b, correct, given: given ?? "" } }))
                      }
                    />
                  </div>
                ) : isExercise(block) ? (
                  <p key={b} className="text-sm text-zinc-600 dark:text-zinc-400">
                    {(() => {
                      const r = results.find((x) => x.index === b);
                      return r ? (r.correct ? "✓ " : "✗ ") : "· ";
                    })()}
                    {exercisePrompt(block)}
                  </p>
                ) : (
                  <div key={b} className="card !p-4">
                    <BlockView block={block} onAnswered={() => undefined} />
                  </div>
                ),
              )}
            </div>
          );
        })}
        {pending && (
          <>
            <p className="ml-12 w-fit justify-self-end rounded-lg bg-indigo-600 px-3 py-2 text-white">
              {pending}
            </p>
            <p className="text-sm text-zinc-500" role="status">
              L&apos;assistant prépare la suite…
            </p>
          </>
        )}
        {remembered.length > 0 && (
          <ul className="text-xs text-zinc-500">
            {remembered.map((n) => (
              <li key={n.id}>
                📝 Retenu dans ton profil ({NOTE_LABELS[n.kind].toLowerCase()}) : {n.text}
              </li>
            ))}
          </ul>
        )}
        {error && <ErrorBox message={error} />}
        <div ref={end} />
      </div>

      {done && (
        <div className="card grid gap-2">
          <p className="font-semibold">
            Séance terminée. Tu peux continuer quand même, ou en lancer une autre.
          </p>
          <button type="button" className="btn btn-ghost btn-sm w-fit" onClick={onLeave}>
            Nouvelle séance
          </button>
        </div>
      )}

      <div className="grid gap-2">
        {expected.length > 0 && (
          <p className="text-sm text-zinc-500">
            {answeredCount}/{expected.length} exercice{expected.length > 1 ? "s" : ""} fait
            {answeredCount > 1 ? "s" : ""} : réponds, puis continue.
          </p>
        )}
        {waiting && waiting.suggestions.length > 0 && !pending && (
          <div className="flex flex-wrap gap-2">
            {waiting.suggestions.map((s) => (
              <button
                key={s}
                type="button"
                onClick={() => void send(s)}
                className="rounded-full border border-indigo-300 px-3 py-1.5 text-sm text-indigo-700 hover:bg-indigo-50 dark:border-indigo-800 dark:text-indigo-300 dark:hover:bg-indigo-950"
              >
                {s}
              </button>
            ))}
          </div>
        )}
        <form onSubmit={submit} className="flex flex-wrap gap-2">
          <input
            aria-label="Ta réponse à l'assistant"
            value={text}
            onChange={(e) => setText(e.target.value)}
            maxLength={4000}
            placeholder="Réponds, pose une question, demande d'aller plus vite…"
            className="input min-w-0 flex-1"
          />
          <button type="submit" className="btn" disabled={Boolean(pending)}>
            {text.trim() ? "Envoyer" : "Continuer"}
          </button>
        </form>
        <div className="flex flex-wrap gap-4 text-sm">
          {!done && (
            <button
              type="button"
              className="text-indigo-600 hover:underline"
              disabled={Boolean(pending)}
              onClick={() => void send("", true)}
            >
              Terminer et faire le bilan
            </button>
          )}
          <button type="button" className="text-zinc-500 hover:underline" onClick={onLeave}>
            Mes séances
          </button>
        </div>
      </div>
    </div>
  );
}

/** Révision d'un cours menée de bout en bout par l'assistant (ASR-*). */
export function CoachView() {
  const { id } = useParams<{ id: string }>();
  const courseId = Number(id);
  const { data, error, reload } = useResource(
    useCallback(() => Promise.all([api.getCourse(courseId), api.listCoach(courseId)]), [courseId]),
  );
  const [open, setOpen] = useState<CoachSession | null>(null);

  if (!data)
    return error ? (
      <ErrorBox message={error} onRetry={reload} />
    ) : (
      <p className="text-zinc-500">Chargement…</p>
    );
  const [course, sessions] = data;

  return (
    <div className="mx-auto grid w-full max-w-3xl gap-6">
      <header className="grid gap-2">
        <Link href={`/courses/${course.id}`} className="text-sm text-indigo-600 hover:underline">
          ← {course.title}
        </Link>
        <h1 className="text-3xl font-bold tracking-tight">Réviser avec l&apos;assistant</h1>
        <p className="reading text-zinc-600 dark:text-zinc-400">
          L&apos;assistant mène toute la révision : il rappelle l&apos;essentiel des leçons, te pose des
          exercices, regarde tes réponses et s&apos;adapte à ton niveau. Dis-lui d&apos;aller plus vite, de
          réexpliquer ou de sauter une partie. Le parcours normal reste là, à côté.
        </p>
      </header>
      {open ? (
        <SessionPanel
          key={open.id}
          initial={open}
          onLeave={() => {
            setOpen(null);
            reload();
          }}
        />
      ) : (
        <StartPanel course={course} sessions={sessions} onOpen={setOpen} onDeleted={reload} />
      )}
    </div>
  );
}
