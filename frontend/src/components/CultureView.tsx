"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useState } from "react";
import { api } from "@/lib/api";
import { type CultureTheme, type QuizRequest, successRate, tasteLabel } from "@/lib/culture";
import { useResetOnHide, useResource } from "@/lib/useResource";
import { ErrorBox } from "./ErrorBox";

const LEVEL_TAG: Record<number, string> = { 1: "tag-moss", 2: "tag-sun", 3: "tag-rust" };

/** Espace culture générale (CUL-*) : défi du jour, thèmes, sujet précis, à revoir. */
export function CultureView() {
  const router = useRouter();
  const { data, error, reload } = useResource(useCallback(() => api.getCulture(), []));
  // Partie en préparation (l'IA peut écrire des questions : quelques secondes).
  const [busy, setBusy] = useState<string | null>(null);
  const [startError, setStartError] = useState<string | null>(null);
  const [subject, setSubject] = useState("");
  // Au retour sur la page (gardée par Next), la partie lancée n'est plus « en préparation ».
  useResetOnHide(() => {
    setBusy(null);
    setStartError(null);
  });

  if (error) return <ErrorBox message={error} onRetry={reload} />;
  if (!data) return <p className="text-zinc-500">Chargement…</p>;

  const start = (key: string, body: QuizRequest) => {
    setBusy(key);
    setStartError(null);
    api.createQuiz(body).then(
      (quiz) => router.push(`/culture/partie/${quiz.id}`),
      (e: unknown) => {
        setBusy(null);
        setStartError(e instanceof Error ? e.message : String(e));
      },
    );
  };
  const rate = successRate(data.correct, data.answered);
  const daily = data.daily;

  return (
    <>
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="grid gap-1">
          <p className="eyebrow">10 questions · une explication après chaque réponse · sans chrono</p>
          <h1 className="text-4xl font-bold">Culture G</h1>
        </div>
        {data.answered > 0 && (
          <p className="text-sm text-zinc-500">
            {data.correct} bonne{data.correct > 1 ? "s" : ""} réponse{data.correct > 1 ? "s" : ""} sur{" "}
            {data.answered} · {rate} %
          </p>
        )}
      </header>

      {busy && (
        <p className="panel-ok" role="status">
          Préparation de la partie… S&apos;il manque des questions nouvelles, l&apos;IA en écrit (quelques
          secondes).
        </p>
      )}
      {startError && <ErrorBox message={startError} />}

      <div className="grid gap-4 md:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        <section className="card grid content-start gap-3" aria-labelledby="defi">
          <p className="eyebrow">
            {new Date(`${daily.day}T12:00:00`).toLocaleDateString("fr-FR", { dateStyle: "full" })}
          </p>
          <h2 id="defi" className="text-2xl font-bold">
            🏆 Défi du jour
          </h2>
          <p className="text-zinc-600 dark:text-zinc-300">
            10 questions de tous les thèmes, les mêmes pour tout le monde aujourd&apos;hui. Une seule partie
            compte.
          </p>
          <p className="text-sm text-zinc-500">
            {daily.players === 0
              ? "Personne ne l'a encore fini aujourd'hui."
              : `${daily.players} joueur${daily.players > 1 ? "s" : ""} l'${daily.players > 1 ? "ont" : "a"} fini aujourd'hui.`}
          </p>
          {daily.finished && daily.quiz_id !== null ? (
            <div className="flex flex-wrap items-center gap-3">
              <span className="stamp stamp-in">Fait · {daily.correct}/10</span>
              <Link href={`/culture/partie/${daily.quiz_id}`} className="btn btn-ghost btn-sm">
                Revoir mes réponses
              </Link>
            </div>
          ) : (
            <button
              type="button"
              className="btn btn-rust w-fit"
              disabled={busy !== null}
              onClick={() =>
                daily.quiz_id !== null
                  ? router.push(`/culture/partie/${daily.quiz_id}`)
                  : start("daily", { kind: "daily" })
              }
            >
              {busy === "daily"
                ? "Préparation…"
                : daily.quiz_id !== null
                  ? "Reprendre le défi"
                  : "Jouer le défi"}
            </button>
          )}
        </section>

        <section className="card grid content-start gap-3" aria-labelledby="revoir">
          <h2 id="revoir" className="text-2xl font-bold">
            🔁 À revoir
          </h2>
          <p className="text-sm text-zinc-500">
            Une question ratée revient le lendemain, puis 3 jours plus tard. Juste deux fois de suite :
            acquise.
          </p>
          {data.reviews_due > 0 ? (
            <button
              type="button"
              className="btn w-fit"
              disabled={busy !== null}
              onClick={() => start("review", { kind: "review" })}
            >
              {busy === "review"
                ? "Préparation…"
                : `Revoir ${Math.min(data.reviews_due, 10)} question${data.reviews_due > 1 ? "s" : ""}`}
            </button>
          ) : (
            <p>
              {data.reviews_open > 0
                ? `Rien aujourd'hui · ${data.reviews_open} question${data.reviews_open > 1 ? "s" : ""} prévue${data.reviews_open > 1 ? "s" : ""} plus tard.`
                : "Rien à revoir pour l'instant."}
            </p>
          )}
        </section>
      </div>

      <section className="grid gap-3" aria-labelledby="sujet">
        <h2 id="sujet" className="text-2xl font-bold">
          Un sujet précis
        </h2>
        <form
          className="flex flex-wrap gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (subject.trim().length >= 2) start("subject", { kind: "subject", subject: subject.trim() });
          }}
        >
          <input
            className="input min-w-0 flex-1"
            value={subject}
            maxLength={120}
            onChange={(e) => setSubject(e.target.value)}
            placeholder="Les volcans, la Rome antique, les échecs…"
            aria-label="Sujet du quiz"
          />
          <button type="submit" className="btn" disabled={busy !== null || subject.trim().length < 2}>
            {busy === "subject" ? "Préparation…" : "Jouer"}
          </button>
        </form>
        {data.subjects.length > 0 && (
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-sm text-zinc-500">Quiz prêts :</span>
            {data.subjects.map((s) => (
              <button
                key={s.subject}
                type="button"
                className="chip"
                disabled={busy !== null}
                title={`${s.questions} questions, ${s.unseen} jamais vues`}
                onClick={() => start(`subject:${s.subject}`, { kind: "subject", subject: s.subject })}
              >
                {s.subject}
                {s.unseen === 0 && " ✓"}
              </button>
            ))}
          </div>
        )}
        {!data.has_ai && (
          <p className="text-sm text-zinc-500">
            Sans IA, seuls les quiz déjà écrits sont jouables.{" "}
            <Link href="/settings" className="underline">
              Ajouter une IA
            </Link>
          </p>
        )}
      </section>

      <section className="grid gap-3" aria-labelledby="themes">
        <h2 id="themes" className="text-2xl font-bold">
          Thèmes
        </h2>
        <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {data.themes.map((t) => (
            <ThemeCard
              key={t.code}
              theme={t}
              busy={busy === `theme:${t.code}`}
              disabled={busy !== null}
              onPlay={() => start(`theme:${t.code}`, { kind: "theme", theme: t.code })}
            />
          ))}
          <li className="card grid content-start gap-2">
            <p className="flex items-center gap-2 text-lg font-bold">
              <span aria-hidden className="text-2xl">
                🎲
              </span>
              Mélange
            </p>
            <p className="text-sm text-zinc-500">Un peu de tout, de facile à difficile.</p>
            <button
              type="button"
              className="btn btn-ghost btn-sm w-fit"
              disabled={busy !== null}
              onClick={() => start("mix", { kind: "mix" })}
            >
              {busy === "mix" ? "Préparation…" : "Jouer"}
            </button>
          </li>
        </ul>
      </section>

      {data.recent.length > 0 && (
        <section className="grid gap-3" aria-labelledby="parties">
          <h2 id="parties" className="text-2xl font-bold">
            Mes dernières parties
          </h2>
          <ul className="card grid divide-y divide-zinc-200 p-0 dark:divide-zinc-800">
            {data.recent.map((q) => (
              <li key={q.id}>
                <Link
                  href={`/culture/partie/${q.id}`}
                  className="flex items-center justify-between gap-3 px-5 py-3 hover:bg-[var(--soft)]"
                >
                  <span className="font-semibold">{q.title}</span>
                  <span className="text-sm text-zinc-500">
                    {q.finished ? `${q.correct}/${q.total}` : `en cours · ${q.answered}/${q.total}`}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}

      <p className="note-hand">
        Une question donne envie d&apos;en savoir plus ? Après ta réponse, « En faire un cours » lance un
        cours sur le sujet.
      </p>
    </>
  );
}

function ThemeCard({
  theme: t,
  busy,
  disabled,
  onPlay,
}: {
  theme: CultureTheme;
  busy: boolean;
  disabled: boolean;
  onPlay: () => void;
}) {
  const rate = successRate(t.correct, t.answered);
  const taste = tasteLabel(t.interest);
  return (
    <li className="card grid content-start gap-2">
      <div className="flex items-center justify-between gap-2">
        <p className="flex items-center gap-2 text-lg font-bold">
          <span aria-hidden className="text-2xl">
            {t.icon}
          </span>
          {t.label}
        </p>
        <span className="flex flex-wrap gap-1">
          {taste && (
            <span className="tag" title="D'après tes notes « intéressant / pas intéressant »">
              {taste}
            </span>
          )}
          <span className={`tag ${LEVEL_TAG[t.level] ?? ""}`} title="Niveau de ce thème">
            {t.level_label}
          </span>
        </span>
      </div>
      <p className="text-sm text-zinc-500">
        {t.answered > 0 ? `${t.correct}/${t.answered} justes (${rate} %)` : "Pas encore joué"}
        {t.available > 0 &&
          (t.unseen === 0
            ? " · aucune question nouvelle"
            : ` · ${t.unseen} question${t.unseen > 1 ? "s" : ""} nouvelle${t.unseen > 1 ? "s" : ""}`)}
      </p>
      <button type="button" className="btn btn-ghost btn-sm w-fit" disabled={disabled} onClick={onPlay}>
        {busy ? "Préparation…" : "Jouer"}
      </button>
    </li>
  );
}
