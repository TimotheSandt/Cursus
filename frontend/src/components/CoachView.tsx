"use client";

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import {
  api,
  type AIPick,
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
  IMPORTANCES,
  MASTERY,
  PACES,
  resultsAfter,
  scoreText,
  userTurnText,
  waitingTurn,
} from "@/lib/coach";
import { isChapters } from "@/lib/courseFormat";
import { NOTE_LABELS } from "@/lib/profile";
import { useResource } from "@/lib/useResource";
import { useCourseNav } from "@/lib/navCourse";
import { AIPicker } from "./AIPicker";
import { BlockView } from "./blocks/BlockView";
import { GraderProvider } from "./blocks/LessonContext";
import { Markdown } from "./blocks/Markdown";
import { CoachMini } from "./CoachMini";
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

/** Partie révisée, d'après l'adresse (`niveau`, `partie`) : tout le cours, un chapitre ou un
 * petit chapitre de ce chapitre ; le point de départ a sa propre page (`/courses/{id}/point`). */
export type CoachScope = { levelId: number | null; moduleId: number | null; title: string; point: boolean };

const POINT_TITLE = "Point de départ";

function scopeOf(
  course: Course,
  levelParam: string | null,
  partParam: string | null,
  point: boolean,
): CoachScope {
  if (point) return { levelId: null, moduleId: null, title: POINT_TITLE, point: true };
  const level = course.levels.find((lv) => lv.id === Number(levelParam) && lv.status === "ready");
  if (!level) return { levelId: null, moduleId: null, title: "Tout le cours", point: false };
  const part = level.modules.find((m) => m.id === Number(partParam) && m.kind === "module");
  return part
    ? { levelId: level.id, moduleId: part.id, title: `${level.title} › ${part.title}`, point: false }
    : { levelId: level.id, moduleId: null, title: level.title, point: false };
}

/** Révision d'une partie : reprendre une séance de cette partie ou en commencer une nouvelle
 * (rythme, consigne de départ sur plusieurs lignes ; l'IA se choisit dans la discussion). */
function StartPanel({
  course,
  scope,
  sessions,
  onOpen,
  onDeleted,
}: {
  course: Course;
  scope: CoachScope;
  sessions: CoachSummary[];
  onOpen: (session: CoachSession) => void;
  onDeleted: () => void;
}) {
  const mine = sessions.filter((s) =>
    scope.point
      ? s.kind === "point"
      : s.kind !== "point" && s.level_id === scope.levelId && (s.module_id ?? null) === scope.moduleId,
  );
  const pointDone = sessions.some((s) => s.kind === "point" && s.status === "done");
  const [fresh, setFresh] = useState(mine.length === 0);
  const [pace, setPace] = useState<CoachPace>("normal");
  const [goal, setGoal] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const start = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const reply = await api.startCoach(course.id, {
        level_id: scope.levelId,
        module_id: scope.moduleId,
        pace,
        goal,
        point: scope.point,
      });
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
      {!scope.point && !pointDone && (
        <div className="card grid gap-2 border-amber-300 bg-amber-50 dark:border-amber-800 dark:bg-amber-950/40">
          <p className="font-semibold">
            🧭 Fais d&apos;abord le point de départ (une fois pour tout le cours)
          </p>
          <p className="text-sm text-zinc-600 dark:text-zinc-400">
            Un petit échange et un court test : l&apos;assistant voit ton niveau et ce qui compte pour toi, et
            chaque séance part de ce bilan. Tu peux aussi réviser tout de suite.
          </p>
          <Link href={`/courses/${course.id}/point`} className="btn btn-sm w-fit">
            Faire le point de départ
          </Link>
        </div>
      )}
      {mine.length > 0 && (
        <section className="grid gap-2" aria-labelledby="seances">
          <h2 id="seances" className="text-xl font-bold">
            {scope.point ? "Ton point de départ" : "Reprendre une séance"}
          </h2>
          <ul className="grid gap-2">
            {mine.map((s) => (
              <li key={s.id} className="card flex flex-wrap items-center gap-3 !p-3">
                <div className="grid flex-1 gap-0.5 text-sm">
                  <span className="font-semibold">
                    {new Date(s.updated_at).toLocaleDateString("fr-FR")} ·{" "}
                    {PACES.find((p) => p.value === s.pace)?.label}
                    {s.status === "done" && " · terminée"}
                  </span>
                  <span className="text-zinc-500">
                    {s.covered}/{s.total} leçons revues · {scoreText(s.correct, s.answered)}
                    {s.goal && ` · « ${s.goal.split("\n")[0].slice(0, 80)} »`}
                  </span>
                </div>
                <button type="button" className="btn btn-rust btn-sm" onClick={() => void open(s.id)}>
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
          {!fresh && (
            <button type="button" className="btn btn-ghost w-fit" onClick={() => setFresh(true)}>
              {scope.point ? "Refaire le point" : "+ Nouvelle séance"}
            </button>
          )}
        </section>
      )}

      {(fresh || mine.length === 0) && (
        <form onSubmit={start} className="card grid gap-4">
          <h2 className="text-xl font-bold">
            {scope.point ? "Faire le point de départ" : "Nouvelle séance"}
          </h2>
          <div className="grid gap-1 text-sm">
            <span className="font-semibold">Rythme</span>
            <PacePicker value={pace} onChange={setPace} />
            <span className="text-zinc-500">
              {PACES.find((p) => p.value === pace)?.hint}. Tu peux en changer en route.
            </span>
          </div>
          <label className="grid gap-1 text-sm">
            <span className="font-semibold">Pour l&apos;assistant (facultatif)</span>
            <textarea
              className="input"
              value={goal}
              maxLength={3000}
              rows={Math.min(10, Math.max(3, goal.split("\n").length + 1))}
              onChange={(e) => setGoal(e.target.value)}
              placeholder={
                "Ex. : examen jeudi, je bloque sur les exercices de calcul.\n" +
                "Insiste sur les définitions, je connais déjà le chapitre 1."
              }
            />
            <span className="text-zinc-500">
              L&apos;IA est celle des Réglages (ou une autre de ta liste) ; tu peux en changer dans la
              discussion.
            </span>
          </label>
          <button type="submit" className="btn btn-rust w-fit" disabled={busy}>
            {busy
              ? "L'assistant prépare la séance…"
              : scope.point
                ? "Faire le point"
                : "Commencer la révision"}
          </button>
        </form>
      )}
      {error && <ErrorBox message={error} />}
    </div>
  );
}

/** Niveau sur un point : cinq cases, remplies selon ce que l'élève maîtrise. */
function MasteryMeter({ level }: { level: CoachPlanItem["level"] }) {
  const m = MASTERY[level] ?? MASTERY.a_voir;
  return (
    <span className="inline-flex items-center gap-1" title={`Ton niveau : ${m.label}`}>
      <span className="inline-flex gap-0.5" aria-hidden>
        {[1, 2, 3, 4, 5].map((i) => (
          <span
            key={i}
            className={`h-2 w-2.5 rounded-sm ${i <= m.filled ? m.color : "bg-zinc-300 dark:bg-zinc-700"}`}
          />
        ))}
      </span>
      <span className="text-xs text-zinc-600 dark:text-zinc-400">{m.label}</span>
    </span>
  );
}

/** Plan de révision de la partie révisée, toujours visible sur le côté : chaque point avec son
 * importance et ton niveau, et ton niveau actuel ; l'assistant le met à jour avec tes réponses. */
function PlanAside({ session }: { session: CoachSession }) {
  const plan = session.plan;
  const done = plan.filter((p) => p.covered).length;
  const pct = session.total ? Math.round((100 * session.covered) / session.total) : 0;
  return (
    <aside
      aria-label="Plan de révision"
      className="card grid content-start gap-3 !p-4 lg:sticky lg:top-20 lg:max-h-[calc(100vh-6rem)] lg:overflow-y-auto print:hidden"
    >
      <div className="grid gap-0.5">
        <p className="eyebrow">Plan de révision</p>
        <p className="font-semibold">{session.scope}</p>
        {session.ai_by && (
          <p className="text-sm text-zinc-500">Séance menée par l&apos;IA de {session.ai_by}</p>
        )}
      </div>
      <div className="grid gap-1 rounded-md bg-indigo-50 p-2.5 text-sm dark:bg-indigo-950/50">
        <span className="text-xs font-semibold tracking-wide text-indigo-700 uppercase dark:text-indigo-300">
          Ton niveau actuel
        </span>
        <span data-testid="coach-level-now">
          {session.level_now ?? "L'assistant l'estime dès tes premières réponses."}
        </span>
      </div>
      <div className="grid gap-1 text-xs text-zinc-500">
        <span>
          {session.covered}/{session.total} points revus · {scoreText(session.correct, session.answered)}
        </span>
        <div className="bar" aria-hidden>
          <span style={{ width: `${pct}%` }} />
        </div>
      </div>
      {plan.length === 0 ? (
        <p className="text-sm text-zinc-500">
          {session.kind === "point"
            ? "Le plan arrive avec le bilan du point de départ."
            : "L'assistant fait le plan de cette partie à son premier message."}
        </p>
      ) : (
        <ol className="grid gap-2 text-sm" data-testid="coach-plan">
          <li className="text-xs text-zinc-500">
            {done}/{plan.length} faits · l&apos;essentiel et tes points faibles d&apos;abord
          </li>
          {plan.map((item, n) => {
            const imp = IMPORTANCES[item.importance] ?? IMPORTANCES.important;
            return (
              <li
                key={item.lesson_id}
                className={`grid grid-cols-[1.25rem_1fr] gap-x-1.5 gap-y-1 ${item.covered ? "opacity-70" : ""}`}
              >
                <span className="text-right font-semibold">{item.covered ? "✓" : `${n + 1}.`}</span>
                <span className="grid">
                  {session.module_id === null && item.where && (
                    <span className="text-xs text-zinc-500">{item.where}</span>
                  )}
                  <span className="font-semibold">{item.title}</span>
                </span>
                <span />
                <span className="flex flex-wrap items-center gap-2">
                  <span className={imp.tag}>{imp.label}</span>
                  <MasteryMeter level={item.level} />
                </span>
                <span />
                <span className="text-xs text-zinc-500">{item.reason}</span>
              </li>
            );
          })}
        </ol>
      )}
      {session.assessment && (
        <details className="text-sm" open={session.kind === "point"}>
          <summary className="cursor-pointer font-semibold">Bilan du point de départ</summary>
          <p className="mt-1 whitespace-pre-line text-zinc-600 dark:text-zinc-400">{session.assessment}</p>
        </details>
      )}
    </aside>
  );
}

type Tab = "seance" | "mini" | "fiche";
const TABS: { id: Tab; label: string }[] = [
  { id: "seance", label: "🎓 Séance" },
  { id: "mini", label: "📘 Mini cours" },
  { id: "fiche", label: "📄 Fiche de révision" },
];

/** Séance en cours : l'assistant parle, pose des exercices ; l'élève répond et le guide. Le
 * plan de révision reste visible sur le côté. */
function SessionPanel({
  initial,
  courseTitle,
  onLeave,
}: {
  initial: CoachSession;
  courseTitle: string;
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
  const withPlan = (main: ReactNode) => (
    <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_21rem]">
      <div className="order-2 grid min-w-0 gap-5 lg:order-1">{main}</div>
      <div className="order-1 lg:order-2 lg:self-stretch">
        <PlanAside session={session} />
      </div>
    </div>
  );
  if (tab === "fiche")
    return withPlan(
      <>
        {tabs}
        <CoachSheet session={session} courseTitle={courseTitle} onChange={setSession} />
      </>,
    );
  if (tab === "mini")
    return withPlan(
      <>
        {tabs}
        <CoachMini session={session} onChange={setSession} />
      </>,
    );

  return withPlan(
    <>
      {tabs}
      <div className="card grid gap-2 !p-3" aria-label="Réglages de la séance">
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <span className="font-semibold">Rythme</span>
          <PacePicker value={pace} onChange={setPace} />
        </div>
        {session.phase === "diagnostic" && (
          <p className="text-sm">
            <span className="tag tag-sun">On fait le point</span> Dis à l&apos;assistant ce que tu sais et ce
            qui compte pour toi, puis réponds au petit test : chaque séance partira de ce bilan.
          </p>
        )}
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
            {session.kind === "point"
              ? "Point de départ fait : ton bilan et ton plan sont à côté. Chaque séance partira de là."
              : "Séance terminée. Garde ta fiche de révision, relis le mini cours et son test quand tu veux tout revoir vite, ou continue quand même."}
          </p>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn btn-sm" onClick={() => setTab("fiche")}>
              📄 Ma fiche de révision
            </button>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setTab("mini")}>
              📘 Mini cours
            </button>
            <button type="button" className="btn btn-ghost btn-sm" onClick={onLeave}>
              Nouvelle séance
            </button>
          </div>
        </div>
      )}

      <div
        className="sticky bottom-0 z-10 -mx-1 grid gap-2 border-t border-zinc-200 bg-[var(--paper)] px-1 pt-2 pb-3 dark:border-zinc-800"
        aria-label="Écrire à l'assistant"
      >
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
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
          <AIPicker use="coach" value={chosenAI} onChange={changeAI} disabled={Boolean(pending)} />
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
        {aiError && <p className="text-xs text-red-600">{aiError}</p>}
      </div>
    </>,
  );
}

/** Travailler un cours ou réviser un examen avec l'assistant (ASR-*) : l'outil principal. */
export function CoachView({ point = false }: { point?: boolean }) {
  const { id } = useParams<{ id: string }>();
  const courseId = Number(id);
  const { data, error, reload } = useResource(
    useCallback(() => Promise.all([api.getCourse(courseId), api.listCoach(courseId)]), [courseId]),
  );
  // Séance ouverte, avec la partie où elle l'a été : changer de partie (un autre chapitre, le
  // point de départ) ne rouvre jamais la séance d'une autre partie.
  const [opened, setOpened] = useState<{ scope: string; session: CoachSession } | null>(null);
  const searchParams = useSearchParams();
  useCourseNav(data?.[0]);

  if (!data)
    return error ? (
      <ErrorBox message={error} onRetry={reload} />
    ) : (
      <p className="text-zinc-500">Chargement…</p>
    );
  const [course, sessions] = data;
  const scope = scopeOf(
    course,
    searchParams.get("niveau"),
    searchParams.get("partie"),
    point || searchParams.get("point") !== null, // ancienne adresse `reviser?point=1`
  );
  const scopeKey = `${scope.levelId}-${scope.moduleId}-${scope.point}`;
  const open = opened?.scope === scopeKey ? opened.session : null;
  const setOpen = (session: CoachSession | null) => setOpened(session ? { scope: scopeKey, session } : null);
  // Un cours se navigue depuis sa page (ses chapitres) ; un parcours, depuis la page du niveau.
  const back =
    scope.levelId && !isChapters(course.format)
      ? `/courses/${course.id}/niveaux/${scope.levelId}`
      : `/courses/${course.id}`;

  return (
    <div className={`mx-auto grid w-full gap-6 ${open ? "max-w-6xl" : "max-w-3xl"}`}>
      <header className="grid gap-2 print:hidden">
        <Link href={back} className="text-sm text-indigo-600 hover:underline">
          ← {scope.levelId && !isChapters(course.format) ? scope.title.split(" › ")[0] : course.title}
        </Link>
        <p className="eyebrow">{scope.point ? "Avant de réviser" : "Réviser avec l'assistant"}</p>
        <h1 className="text-3xl font-bold tracking-tight">{scope.title}</h1>
        <p className="reading text-zinc-600 dark:text-zinc-400">
          {scope.point
            ? "Un petit échange sur ce que tu sais et ce qui compte pour toi, puis un court test sur tout le cours. L'assistant en tire ton bilan et ton niveau, une fois pour toutes : chaque séance de révision partira de là."
            : "L'assistant part du point de départ fait sur tout le cours, range la révision de cette partie (l'essentiel et tes points faibles d'abord) et la mène : rappels, exercices, questions ouvertes qu'il corrige. Ton plan et ton niveau restent sur le côté. À la fin, ta fiche de révision en PDF et un mini cours avec un test qui résume tout."}
        </p>
      </header>
      {open ? (
        <SessionPanel
          key={open.id}
          initial={open}
          courseTitle={course.title}
          onLeave={() => {
            setOpen(null);
            reload();
          }}
        />
      ) : (
        <StartPanel
          key={scopeKey}
          course={course}
          scope={scope}
          sessions={sessions}
          onOpen={setOpen}
          onDeleted={reload}
        />
      )}
    </div>
  );
}
