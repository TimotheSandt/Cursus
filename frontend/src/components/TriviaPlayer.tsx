"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useState } from "react";
import { api } from "@/lib/api";
import {
  courseTopics,
  DIFFICULTY_LABELS,
  difficultyLabel,
  firstUnanswered,
  levelChange,
  preparationText,
  type Quiz,
  type QuizRequest,
  type QuizResult,
  type Rating,
  RATINGS,
  rankingText,
  rateText,
  rightAnswerText,
  replayRequest,
  scoreComment,
  THEME_INFO,
  type TriviaQuestion,
} from "@/lib/culture";
import { cultureReason } from "@/lib/ideas";
import { notifyLearning } from "@/lib/learning";
import { useQuizStart } from "@/lib/useQuizStart";
import { useResetOnHide, useResource } from "@/lib/useResource";
import { DifficultyDialog } from "./DifficultyDialog";
import { ErrorBox } from "./ErrorBox";
import { HumanTag } from "./HumanTag";
import { RewardPanel } from "./RewardPanel";
import { CourseSuggestions } from "./SavedIdeas";
import { TriviaExplanation } from "./TriviaExplanation";

/** Une partie de culture G : une question à la fois, l'explication après chaque réponse. */
export function TriviaPlayer() {
  const { id } = useParams<{ id: string }>();
  const quizId = Number(id);
  const { data, error, reload } = useResource(useCallback(() => api.getQuiz(quizId), [quizId]));
  // Questions répondues pendant cette visite (la réponse du serveur, avec l'explication).
  const [answered, setAnswered] = useState<Record<number, TriviaQuestion>>({});
  const [result, setResult] = useState<QuizResult | null>(null);
  // Question affichée ; null : la première sans réponse.
  const [index, setIndex] = useState<number | null>(null);
  const [sending, setSending] = useState(false);
  const [answerError, setAnswerError] = useState<string | null>(null);

  if (error) return <ErrorBox message={error} onRetry={reload} />;
  if (!data) return <p className="text-zinc-500">Chargement…</p>;

  const quiz: Quiz = { ...data, questions: data.questions.map((q) => answered[q.id] ?? q) };
  const final = result ?? quiz.result;
  const current = index ?? firstUnanswered(data);
  const question = quiz.questions[current];

  const answer = (choice: number) => {
    if (!question || question.choice !== null || sending) return;
    setSending(true);
    setAnswerError(null);
    api.answerQuiz(quiz.id, question.id, choice).then(
      (out) => {
        setSending(false);
        setAnswered((a) => ({ ...a, [out.question.id]: out.question }));
        setIndex(current);
        if (out.result) {
          setResult(out.result);
          notifyLearning();
        }
      },
      (e: unknown) => {
        setSending(false);
        setAnswerError(e instanceof Error ? e.message : String(e));
      },
    );
  };

  const showResults = !question || (final !== null && index === null);

  return (
    <>
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div className="grid gap-1">
          <Link href="/culture" className="text-sm font-semibold text-indigo-600 dark:text-indigo-300">
            ← Culture G
          </Link>
          <h1 className="text-3xl font-bold">{quiz.title}</h1>
          {quiz.difficulty && <p className="text-sm text-zinc-500">{difficultyLabel(quiz.difficulty)}</p>}
        </div>
        <Dots quiz={quiz} current={showResults ? -1 : current} onPick={(i) => setIndex(i)} />
      </header>

      {showResults && final ? (
        <Results quiz={quiz} result={final} onReview={(i) => setIndex(i)} />
      ) : question ? (
        <QuestionCard
          key={question.id}
          question={question}
          number={current + 1}
          total={quiz.questions.length}
          sending={sending}
          onAnswer={answer}
          error={answerError}
          next={
            question.correct_index === null
              ? null
              : current + 1 < quiz.questions.length
                ? () => setIndex(current + 1)
                : () => setIndex(null)
          }
          last={current + 1 >= quiz.questions.length}
          onReported={() => setAnswered((a) => ({ ...a, [question.id]: { ...question, reported: true } }))}
          onRated={(rating) => setAnswered((a) => ({ ...a, [question.id]: { ...question, rating } }))}
        />
      ) : null}
    </>
  );
}

/** Où on en est : une pastille par question (verte juste, rouge fausse). */
function Dots({ quiz, current, onPick }: { quiz: Quiz; current: number; onPick: (i: number) => void }) {
  return (
    <ol className="flex flex-wrap gap-1.5" aria-label="Questions">
      {quiz.questions.map((q, i) => {
        const color =
          q.correct === null ? "bg-zinc-200 dark:bg-zinc-700" : q.correct ? "bg-emerald-500" : "bg-red-500";
        return (
          <li key={q.id}>
            <button
              type="button"
              className={`block h-3 w-7 rounded-full ${color} ${i === current ? "ring-2 ring-indigo-500 ring-offset-2 dark:ring-offset-zinc-900" : ""}`}
              disabled={q.correct_index === null}
              aria-label={`Question ${i + 1}${q.correct === null ? "" : q.correct ? " : juste" : " : fausse"}`}
              aria-current={i === current ? "step" : undefined}
              onClick={() => onPick(i)}
            />
          </li>
        );
      })}
    </ol>
  );
}

function QuestionCard({
  question: q,
  number,
  total,
  sending,
  onAnswer,
  error,
  next,
  last,
  onReported,
  onRated,
}: {
  question: TriviaQuestion;
  number: number;
  total: number;
  sending: boolean;
  onAnswer: (choice: number) => void;
  error: string | null;
  next: (() => void) | null;
  last: boolean;
  onReported: () => void;
  onRated: (rating: Rating | null) => void;
}) {
  const theme = THEME_INFO[q.theme];
  // Bonne réponse connue : on a répondu, ou la partie du salon est finie (temps écoulé).
  const done = q.correct_index !== null;
  return (
    <section className="grid gap-4">
      <div className="card grid gap-5">
        <div className="flex flex-wrap items-center gap-2 text-sm text-zinc-500">
          <span>
            Question {number} sur {total}
          </span>
          {theme && (
            <span className="tag">
              {theme.icon} {theme.label}
            </span>
          )}
          <span className="tag">{DIFFICULTY_LABELS[q.difficulty] ?? ""}</span>
          {q.kind === "vrai_faux" && <span className="tag tag-teal">Vrai ou faux ?</span>}
          {q.human && <HumanTag />}
        </div>
        <p className="font-display text-2xl leading-snug font-bold sm:text-3xl">{q.question}</p>
        <div className={`grid gap-3 ${q.kind === "vrai_faux" ? "grid-cols-2" : "sm:grid-cols-2"}`}>
          {q.order.map((i) => {
            const choice = q.choices[i];
            let style = "border-zinc-300 hover:border-indigo-500 dark:border-zinc-700";
            if (done) {
              if (i === q.correct_index) style = "border-emerald-500 bg-emerald-50 dark:bg-emerald-950";
              else if (i === q.choice) style = "border-red-500 bg-red-50 dark:bg-red-950";
              else style = "border-zinc-200 opacity-60 dark:border-zinc-800";
            }
            return (
              <button
                key={i}
                type="button"
                disabled={done || sending}
                aria-pressed={q.choice === i}
                onClick={() => onAnswer(i)}
                className={`rounded-2xl border-2 px-5 py-4 text-left text-lg font-bold transition ${style} ${q.kind === "vrai_faux" ? "text-center text-xl" : ""}`}
              >
                {q.kind === "vrai_faux" ? (i === 0 ? "👍 " : "👎 ") : ""}
                {choice}
              </button>
            );
          })}
        </div>
      </div>
      {error && <ErrorBox message={error} />}
      {done && (
        <div className={`pop grid gap-3 ${q.correct ? "panel-ok" : "panel-ko"}`}>
          <p className="text-lg font-bold">
            {q.correct ? "Bonne réponse" : q.choice === null ? "Pas répondu à temps" : "Raté"} :{" "}
            {rightAnswerText(q)}.
          </p>
          {q.explanation && (
            <div>
              <p className="text-sm text-zinc-600 dark:text-zinc-300">Le saviez-vous ?</p>
              <TriviaExplanation text={q.explanation} highlight={q.highlight} />
            </div>
          )}
          <p className="text-sm">{rateText(q.stats)}</p>
          {q.correct === false && q.rating !== "pas_interessant" && (
            <p className="text-sm">Elle reviendra demain dans « À revoir ».</p>
          )}
          <RatingButtons question={q} onRated={onRated} />
          <div className="flex flex-wrap items-center gap-3">
            {next && (
              <button type="button" className="btn" onClick={next}>
                {last ? "Voir le résultat" : "Suivante →"}
              </button>
            )}
            <ReportButton question={q} onReported={onReported} />
          </div>
          <CourseSuggestions
            key={q.id}
            topics={courseTopics(q)}
            reason={cultureReason(q.question)}
            source="culture"
          />
        </div>
      )}
    </section>
  );
}

/** Note d'intérêt (CUL-13) : oriente « À revoir » et les prochaines parties. */
function RatingButtons({
  question,
  onRated,
}: {
  question: TriviaQuestion;
  onRated: (rating: Rating | null) => void;
}) {
  const [error, setError] = useState<string | null>(null);
  const current = question.rating ?? null;
  const choose = (rating: Rating) => {
    const next = current === rating ? null : rating;
    setError(null);
    api.rateQuestion(question.id, next).then(
      () => onRated(next),
      (e: unknown) => setError(e instanceof Error ? e.message : String(e)),
    );
  };
  return (
    <div
      className="flex flex-wrap items-center gap-2 text-sm"
      role="group"
      aria-label="Cette question t'a plu ?"
    >
      <span className="text-zinc-600 dark:text-zinc-300">Cette question t&apos;a plu ?</span>
      {RATINGS.map((r) => (
        <button
          key={r.value}
          type="button"
          aria-pressed={current === r.value}
          className={`btn btn-sm ${current === r.value ? "" : "btn-ghost"}`}
          onClick={() => choose(r.value)}
        >
          <span aria-hidden>{r.icon}</span> {r.label}
        </button>
      ))}
      {current === "interessant" && (
        <Link href="/culture/interessantes" className="text-zinc-500 underline">
          Retrouver mes questions intéressantes
        </Link>
      )}
      {current === "pas_interessant" && (
        <span className="text-zinc-500">
          Noté : moins de questions de ce genre, et elle ne reviendra pas.
        </span>
      )}
      {error && <span className="text-red-600">{error}</span>}
    </div>
  );
}

function ReportButton({ question, onReported }: { question: TriviaQuestion; onReported: () => void }) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  if (question.reported) return <span className="text-sm text-zinc-500">Signalée, merci.</span>;
  if (!open)
    return (
      <button type="button" className="text-sm text-zinc-500 underline" onClick={() => setOpen(true)}>
        Signaler une erreur
      </button>
    );
  return (
    <form
      className="flex w-full flex-wrap gap-2"
      onSubmit={(e) => {
        e.preventDefault();
        api
          .reportQuestion(question.id, reason)
          .then(onReported, (err: unknown) => setError(err instanceof Error ? err.message : String(err)));
      }}
    >
      <input
        className="input min-w-0 flex-1"
        value={reason}
        maxLength={500}
        onChange={(e) => setReason(e.target.value)}
        placeholder="Qu'est-ce qui ne va pas ? (facultatif)"
        aria-label="Raison du signalement"
      />
      <button type="submit" className="btn btn-sm">
        Signaler
      </button>
      {error && <p className="w-full text-sm text-red-600">{error}</p>}
    </form>
  );
}

function Results({
  quiz,
  result,
  onReview,
}: {
  quiz: Quiz;
  result: QuizResult;
  onReview: (i: number) => void;
}) {
  const { start, preparing, busy, error } = useQuizStart();
  const [asking, setAsking] = useState<QuizRequest | null>(null);
  useResetOnHide(() => setAsking(null));
  const change = levelChange(result);
  const replay = replayRequest(quiz);
  const theme = quiz.theme ? THEME_INFO[quiz.theme] : null;
  return (
    <>
      <section className="card pop grid justify-items-start gap-3">
        <p className="eyebrow">Partie terminée</p>
        <p className="font-display text-5xl font-bold">
          {result.correct}
          <span className="text-2xl text-zinc-500">/{result.total}</span>
        </p>
        <p className="text-lg">{scoreComment(result.correct, result.total)}</p>
        {change === "up" && result.level_after !== null && (
          <p className="stamp stamp-in">
            Niveau {DIFFICULTY_LABELS[result.level_after]} débloqué{theme ? ` en ${theme.label}` : ""}
          </p>
        )}
        {change === "down" && result.level_after !== null && (
          <p className="text-sm text-zinc-600 dark:text-zinc-300">
            Prochaine partie un cran plus facile ({DIFFICULTY_LABELS[result.level_after]}) pour reprendre de
            l&apos;élan.
          </p>
        )}
        {result.ranking && <p className="font-semibold">{rankingText(result.ranking)}</p>}
        {error && <ErrorBox message={error} />}
        {asking && <DifficultyDialog request={asking} onClose={() => setAsking(null)} onStart={start} />}
        {preparing && (
          <p className="panel-ok" role="status">
            <strong>{preparationText(preparing)}</strong> L&apos;IA écrit et vérifie des questions nouvelles :
            cela peut prendre quelques minutes. La partie s&apos;ouvrira toute seule.
          </p>
        )}
        <div className="flex flex-wrap gap-3">
          {replay && (
            <button
              type="button"
              className="btn btn-rust"
              disabled={busy !== null}
              onClick={() => (replay.kind === "review" ? start(replay) : setAsking(replay))}
            >
              {busy ? "Préparation…" : "Nouvelle partie"}
            </button>
          )}
          {quiz.kind === "room" && (
            <Link href="/salons" className="btn btn-rust">
              Retour aux salons
            </Link>
          )}
          <Link href="/culture" className="btn btn-ghost">
            Retour à la culture G
          </Link>
        </div>
      </section>
      {result.reward && <RewardPanel reward={result.reward} lessonTitle={quiz.title} label="Récompenses" />}
      <section className="grid gap-2" aria-labelledby="recap">
        <h2 id="recap" className="text-xl font-bold">
          Les questions
        </h2>
        <ol className="card grid divide-y divide-zinc-200 p-0 dark:divide-zinc-800">
          {quiz.questions.map((q, i) => (
            <li key={q.id}>
              <button
                type="button"
                className="flex w-full items-start gap-3 px-5 py-3 text-left hover:bg-[var(--soft)]"
                onClick={() => onReview(i)}
              >
                <span aria-hidden>{q.correct ? "✅" : "❌"}</span>
                <span className="grid gap-0.5">
                  <span className="font-semibold">{q.question}</span>
                  <span className="text-sm text-zinc-500">
                    {q.correct_index !== null && `Réponse : ${q.choices[q.correct_index]}`}
                  </span>
                </span>
              </button>
            </li>
          ))}
        </ol>
      </section>
    </>
  );
}
