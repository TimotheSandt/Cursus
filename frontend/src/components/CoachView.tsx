"use client";

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import {
  api,
  type AIPick,
  type AssistantUse,
  type CoachPace,
  type CoachPlanItem,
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
  PRIORITIES,
  resultsAfter,
  scoreText,
  userTurnText,
  waitingTurn,
} from "@/lib/coach";
import { NOTE_LABELS } from "@/lib/profile";
import { useResource } from "@/lib/useResource";
import { AIPicker } from "./AIPicker";
import { BlockView } from "./blocks/BlockView";
import { GraderProvider } from "./blocks/LessonContext";
import { Markdown } from "./blocks/Markdown";
import { CoachMini } from "./CoachMini";
import { CoachRace } from "./CoachRace";
import { CoachSheet } from "./CoachSheet";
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

/** Choix de la partie à réviser, du rythme et de l'objectif ; séances précédentes à reprendre. */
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
  const [diagnostic, setDiagnostic] = useState(true);
  const [ai, setAI] = useState<AIPick | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const start = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const reply = await api.startCoach(course.id, { level_id: levelId, pace, goal, diagnostic, ai });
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
        <fieldset className="grid gap-2 text-sm">
          <legend className="mb-1 font-semibold">Quoi réviser</legend>
          <div className="grid gap-2 sm:grid-cols-2">
            {[null, ...ready].map((lv) => {
              const chosen = levelId === (lv?.id ?? null);
              return (
                <label
                  key={lv?.id ?? "tout"}
                  className={`flex cursor-pointer items-start gap-2 rounded-lg border-2 px-3 py-2 ${
                    chosen
                      ? "border-indigo-500 bg-indigo-50 dark:bg-indigo-950"
                      : "border-zinc-200 dark:border-zinc-800"
                  }`}
                >
                  <input
                    type="radio"
                    name="perimetre"
                    className="mt-1 accent-indigo-600"
                    checked={chosen}
                    onChange={() => setLevelId(lv?.id ?? null)}
                  />
                  <span className="grid">
                    <span className="font-semibold">{lv ? lv.title : "Tout le cours"}</span>
                    <span className="text-zinc-500">
                      {lv
                        ? `${lv.lessons_completed}/${lv.lessons_total} étapes faites dans le parcours`
                        : `${ready.length} partie${ready.length > 1 ? "s" : ""}, l'essentiel d'abord`}
                    </span>
                  </span>
                </label>
              );
            })}
          </div>
        </fieldset>
        <div className="grid gap-1 text-sm">
          <span className="font-semibold">Rythme</span>
          <PacePicker value={pace} onChange={setPace} />
          <span className="text-zinc-500">
            {PACES.find((p) => p.value === pace)?.hint}. Tu peux en changer en route.
          </span>
        </div>
        <div className="grid gap-1 text-sm">
          <span className="font-semibold">IA de la séance</span>
          <AIPicker use={coachUse(course)} value={ai} onChange={setAI} />
          <span className="text-zinc-500">Par défaut celle des Réglages ; tu peux en changer en route.</span>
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
        <label className="flex items-start gap-2 text-sm">
          <input
            type="checkbox"
            className="mt-1 accent-indigo-600"
            checked={diagnostic}
            onChange={(e) => setDiagnostic(e.target.checked)}
          />
          <span>
            <span className="font-semibold">Faire le point d&apos;abord (conseillé)</span>
            <br />
            <span className="text-zinc-500">
              Un petit échange sur ce que tu sais et ce qui compte pour toi, puis un court test :
              l&apos;assistant range ensuite la révision, l&apos;essentiel et tes points faibles d&apos;abord.
            </span>
          </span>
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

/** Plan de révision rangé par l'assistant : l'essentiel, puis les points faibles. */
function PlanList({ plan }: { plan: CoachPlanItem[] }) {
  const done = plan.filter((p) => p.covered).length;
  return (
    <details className="card !p-3" open>
      <summary className="cursor-pointer font-semibold">
        Ton plan de révision · {done}/{plan.length}
      </summary>
      <ol className="mt-2 grid gap-1.5 text-sm">
        {plan.map((item, n) => (
          <li
            key={item.lesson_id}
            className={`flex flex-wrap items-baseline gap-2 ${item.covered ? "opacity-60" : ""}`}
          >
            <span className="w-5 text-right font-semibold">{item.covered ? "✓" : `${n + 1}.`}</span>
            <span className="font-semibold">{item.title}</span>
            <span className={PRIORITIES[item.priority].tag}>{PRIORITIES[item.priority].label}</span>
            <span className="basis-full pl-7 text-zinc-500">{item.reason}</span>
          </li>
        ))}
      </ol>
    </details>
  );
}

type Tab = "seance" | "mini" | "fiche" | "course";
const TABS: { id: Tab; label: string }[] = [
  { id: "seance", label: "🎓 Séance" },
  { id: "mini", label: "📘 Mini cours" },
  { id: "fiche", label: "📄 Fiche de révision" },
  { id: "course", label: "🏁 Course contre la montre" },
];

/** Séance en cours : l'assistant parle, pose des exercices ; l'élève répond et le guide. */
/** Réglage d'IA qui vaut pour la révision de ce cours. */
function coachUse(course: Course): AssistantUse {
  return course.format === "revision" ? "coach_exam" : "coach";
}

function SessionPanel({
  initial,
  courseTitle,
  use,
  onLeave,
}: {
  initial: CoachSession;
  courseTitle: string;
  use: AssistantUse;
  onLeave: () => void;
}) {
  const [session, setSession] = useState(initial);
  const [aiError, setAIError] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("seance");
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
    if (tab === "seance") end.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [session.turns.length, pending, tab]);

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

  const changeAI = async (pick: AIPick | null) => {
    setAIError(null);
    try {
      setSession(await api.setCoachAI(session.id, pick));
    } catch (e) {
      setAIError(message(e));
    }
  };
  const chosenAI = session.ai?.model
    ? { connection_id: session.ai.connection_id, model: session.ai.model }
    : null;

  const pct = session.total ? Math.round((100 * session.covered) / session.total) : 0;
  const done = session.status === "done";

  const tabs = (
    <div role="tablist" aria-label="Outils de la séance" className="flex flex-wrap gap-2 print:hidden">
      {TABS.map((t) => (
        <button
          key={t.id}
          type="button"
          role="tab"
          aria-selected={tab === t.id}
          onClick={() => setTab(t.id)}
          className={`btn btn-sm ${tab === t.id ? "" : "btn-ghost"}`}
        >
          {t.label}
        </button>
      ))}
    </div>
  );
  if (tab === "fiche")
    return (
      <div className="grid gap-5">
        {tabs}
        <CoachSheet session={session} courseTitle={courseTitle} onChange={setSession} />
      </div>
    );
  if (tab === "mini")
    return (
      <div className="grid gap-5">
        {tabs}
        <CoachMini session={session} onChange={setSession} />
      </div>
    );
  if (tab === "course")
    return (
      <div className="grid gap-5">
        {tabs}
        <CoachRace session={session} onChange={setSession} />
      </div>
    );

  return (
    <div className="grid gap-5">
      {tabs}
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
        <AIPicker use={use} value={chosenAI} onChange={changeAI} disabled={Boolean(pending)} />
        {aiError && <p className="text-xs text-red-600">{aiError}</p>}
        {session.phase === "diagnostic" && (
          <p className="text-sm">
            <span className="tag tag-sun">On fait le point</span> Dis à l&apos;assistant ce que tu sais et ce
            qui compte pour toi, puis réponds au petit test : il rangera ensuite ta révision.
          </p>
        )}
        {pace !== session.pace && (
          <p className="text-xs text-zinc-500">Nouveau rythme appliqué dès ta prochaine réponse.</p>
        )}
      </div>

      {session.plan.length > 0 && <PlanList plan={session.plan} />}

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
                    <GraderProvider value={(_, answer) => api.gradeCoachAnswer(session.id, b, answer)}>
                      <BlockView
                        block={block}
                        onAnswered={(correct, given) =>
                          isExercise(block) &&
                          setAnswers((a) => ({
                            ...a,
                            [b]: { index: b, correct, given: (given ?? "").slice(0, 1000) },
                          }))
                        }
                      />
                    </GraderProvider>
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
            Séance terminée. Garde ta fiche de révision, relis le mini cours et son test quand tu veux tout
            revoir vite, fais une course pour t&apos;entraîner, ou continue quand même.
          </p>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn btn-sm" onClick={() => setTab("fiche")}>
              📄 Ma fiche de révision
            </button>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setTab("mini")}>
              📘 Mini cours
            </button>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setTab("course")}>
              🏁 Course contre la montre
            </button>
            <button type="button" className="btn btn-ghost btn-sm" onClick={onLeave}>
              Nouvelle séance
            </button>
          </div>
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

/** Travailler un cours ou réviser un examen avec l'assistant (ASR-*) : l'outil principal. */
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
      <header className="grid gap-2 print:hidden">
        <Link href={`/courses/${course.id}`} className="text-sm text-indigo-600 hover:underline">
          ← {course.title}
        </Link>
        <h1 className="text-3xl font-bold tracking-tight">Réviser avec l&apos;assistant</h1>
        <p className="reading text-zinc-600 dark:text-zinc-400">
          Choisis une partie : l&apos;assistant fait le point avec toi, range la révision (l&apos;essentiel et
          tes points faibles d&apos;abord), puis la mène : rappels, exercices, questions ouvertes qu&apos;il
          corrige. À la fin, ta fiche de révision en PDF, un mini cours avec un test qui résume tout, et une
          course contre la montre.
        </p>
      </header>
      {open ? (
        <SessionPanel
          key={open.id}
          initial={open}
          courseTitle={course.title}
          use={coachUse(course)}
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
