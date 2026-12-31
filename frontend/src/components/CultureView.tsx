"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useState } from "react";
import { api } from "@/lib/api";
import { type CultureTheme, preparationText, type QuizRequest, successRate, tasteLabel } from "@/lib/culture";
import { useResetOnHide, useResource } from "@/lib/useResource";
import { useQuizStart } from "@/lib/useQuizStart";
import { useAuth } from "./AuthProvider";
import { DifficultyDialog } from "./DifficultyDialog";
import { ErrorBox } from "./ErrorBox";
import { PopularSubjects } from "./PopularSubjects";
import { QuestionBank } from "./QuestionBank";
import { PendingInvites } from "./RoomInvites";
import { SubjectFinder } from "./SubjectFinder";

const LEVEL_TAG: Record<number, string> = { 1: "tag-moss", 2: "tag-sun", 3: "tag-rust" };

/** Espace culture générale (CUL-*) : défi du jour, thèmes, sujet précis, à revoir. */
export function CultureView() {
  const router = useRouter();
  const { user } = useAuth();
  const { data, error, reload } = useResource(useCallback(() => api.getCulture(), []));
  const { start, preparing, busy, error: startError } = useQuizStart(data?.preparing ?? null);
  // Partie dont on demande la difficulté.
  const [asking, setAsking] = useState<QuizRequest | null>(null);
  useResetOnHide(() => setAsking(null));

  if (error) return <ErrorBox message={error} onRetry={reload} />;
  if (!data) return <p className="text-zinc-500">Chargement…</p>;

  const rate = successRate(data.correct, data.answered);
  const daily = data.daily;

  return (
    <>
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="grid gap-1">
          <p className="eyebrow">10 questions · une explication après chaque réponse · sans chrono</p>
          <h1 className="text-4xl font-bold">Culture G</h1>
        </div>
        {user?.quiz_editor && (
          <Link href="/culture/redaction" className="btn btn-ghost btn-sm">
            ✍️ Rédaction
          </Link>
        )}
        {data.answered > 0 && (
          <p className="text-sm text-zinc-500">
            {data.correct} bonne{data.correct > 1 ? "s" : ""} réponse{data.correct > 1 ? "s" : ""} sur{" "}
            {data.answered} · {rate} %
          </p>
        )}
      </header>

      <PendingInvites />
      {asking && <DifficultyDialog request={asking} onClose={() => setAsking(null)} onStart={start} />}

      {busy && (
        <p className="panel-ok" role="status">
          {preparing ? (
            <>
              <strong>{preparationText(preparing)}</strong> L&apos;IA écrit et vérifie des questions nouvelles
              : cela peut prendre quelques minutes. La partie s&apos;ouvrira toute seule ; tu peux aussi
              quitter cette page et revenir plus tard.
            </>
          ) : (
            "Préparation de la partie…"
          )}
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
            10 questions de tous les thèmes, de plus en plus difficiles, les mêmes pour tout le monde
            aujourd&apos;hui. Une seule partie compte.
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
                  : start({ kind: "daily" })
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

        <div className="grid content-start gap-4">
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
                onClick={() => start({ kind: "review" })}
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

          <section className="card grid content-start gap-3" aria-labelledby="interessantes">
            <h2 id="interessantes" className="text-2xl font-bold">
              🤩 Questions intéressantes
            </h2>
            {data.interesting > 0 ? (
              <Link href="/culture/interessantes" className="btn btn-ghost w-fit">
                {data.interesting > 1 ? `Relire mes ${data.interesting} questions` : "Relire ma question"}
              </Link>
            ) : (
              <p className="text-sm text-zinc-500">
                Note une question « Intéressant » après ta réponse : tu la retrouveras ici, avec son
                explication.
              </p>
            )}
          </section>
        </div>
      </div>

      <PopularSubjects
        popular={data.popular}
        disabled={busy !== null}
        onPlay={(s) => setAsking({ kind: "subject", subject: s })}
      />

      <section className="card flex flex-wrap items-center justify-between gap-4" aria-labelledby="salons">
        <div className="grid gap-1">
          <h2 id="salons" className="text-2xl font-bold">
            ⚔️ Salons entre amis
          </h2>
          <p className="text-zinc-600 dark:text-zinc-300">
            Les mêmes questions au même moment, contre la montre et contre tes amis.
          </p>
        </div>
        <Link href="/salons" className="btn">
          Défier mes amis
        </Link>
      </section>

      <section className="grid gap-3" aria-labelledby="sujet">
        <h2 id="sujet" className="text-2xl font-bold">
          Un sujet précis
        </h2>
        <SubjectFinder
          ready={data.subjects}
          hasAi={data.has_ai}
          disabled={busy !== null}
          preparing={busy === "subject"}
          onPlay={(s) => setAsking({ kind: "subject", subject: s })}
        />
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
              onPlay={() => setAsking({ kind: "theme", theme: t.code })}
            />
          ))}
          <li className="card grid content-start gap-2">
            <p className="flex items-center gap-2 text-lg font-bold">
              <span aria-hidden className="text-2xl">
                🎲
              </span>
              Mélange
            </p>
            <p className="text-sm text-zinc-500">Un peu de tous les thèmes.</p>
            <button
              type="button"
              className="btn btn-ghost btn-sm w-fit"
              disabled={busy !== null}
              onClick={() => setAsking({ kind: "mix" })}
            >
              {busy === "mix" ? "Préparation…" : "Jouer"}
            </button>
          </li>
        </ul>
      </section>

      <QuestionBank
        themes={data.themes}
        hasAi={data.has_ai}
        disabled={busy !== null}
        onChange={reload}
        onPlay={setAsking}
      />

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
