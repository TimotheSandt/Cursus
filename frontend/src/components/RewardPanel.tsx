"use client";

import Link from "next/link";
import { useEffect, useState, useSyncExternalStore, type CSSProperties } from "react";
import { MASTERY_LABELS, type Quest, type Reward } from "@/lib/api";
import { factorLabel, formatXp, goalPercent } from "@/lib/learning";
import { before, confettiPieces, percentOf, performance, questSummary } from "@/lib/motivation";
import { playFanfare, playFinish, setSoundsOn, soundsOn, subscribeSounds } from "@/lib/sounds";
import { MasteryTag } from "./MasteryTag";

const CONFETTI = confettiPieces(36);

function reducedMotion(): boolean {
  return typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
}

/** Compteur qui monte de `from` à `to` (affiché tout de suite si les animations sont réduites). */
function useCountUp(from: number, to: number, delayMs = 0, durationMs = 900): number {
  const [value, setValue] = useState(() => (reducedMotion() ? to : from));
  useEffect(() => {
    if (reducedMotion()) return;
    let frame = 0;
    const start = performance_now() + delayMs;
    const tick = () => {
      const t = Math.min(1, Math.max(0, (performance_now() - start) / durationMs));
      const eased = 1 - (1 - t) ** 3;
      setValue(Math.round(from + (to - from) * eased));
      if (t < 1) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [from, to, delayMs, durationMs]);
  return value;
}

function performance_now(): number {
  return typeof window === "undefined" ? 0 : window.performance.now();
}

/** Barre qui se remplit de `from` à `to` % (animation CSS, sans état). */
function GrowBar({
  from,
  to,
  delay = 0,
  label,
}: {
  from: number;
  to: number;
  delay?: number;
  label: string;
}) {
  return (
    <div
      className="bar"
      role="progressbar"
      aria-label={label}
      aria-valuenow={to}
      aria-valuemin={0}
      aria-valuemax={100}
    >
      <span
        className="grow-bar"
        style={
          {
            width: `${to}%`,
            "--from": `${from}%`,
            "--to": `${to}%`,
            animationDelay: `${delay}ms`,
          } as CSSProperties
        }
      />
    </div>
  );
}

function SoundToggle() {
  const on = useSyncExternalStore(subscribeSounds, soundsOn, () => false);
  return (
    <button
      type="button"
      className="btn btn-ghost btn-sm absolute top-3 right-3 z-10"
      onClick={() => setSoundsOn(!on)}
      aria-pressed={on}
      title={on ? "Couper les sons" : "Remettre les sons"}
    >
      {on ? "🔊" : "🔇"}
      <span className="sr-only">{on ? "Couper les sons" : "Remettre les sons"}</span>
    </button>
  );
}

/**
 * Fin d'étape vivante (maquette M12, retour vivant façon Duolingo/Mimo) : confettis, titre et
 * étoiles selon le score, XP qui défilent, flamme de série, objectif, niveau du compte, quêtes du
 * jour, notions, badges. Les animations se coupent avec « réduire les animations ».
 */
export function RewardPanel({
  reward,
  lessonTitle,
  label = "Étape terminée",
  score,
}: {
  reward: Reward;
  lessonTitle: string;
  /** Début du surtitre (« Récompenses » en culture G). */
  label?: string;
  /** Exercices réussis du premier coup : titre et étoiles. */
  score?: { correct: number; total: number };
}) {
  const perf = score ? performance(score.correct, score.total) : null;
  const gained = reward.xp + reward.quest_xp;
  const xpShown = useCountUp(0, reward.xp, 350);
  const player = reward.player;
  const playerFrom = reward.level_up ? 0 : percentOf(before(player.into, gained), player.needed);
  const goalTo = goalPercent(reward.today);
  const goalFrom = percentOf(before(reward.today.xp, gained), reward.today.goal);
  const factor = factorLabel(reward.factor);
  const quests = questSummary(reward.quests);
  const chestJustOpened = quests.all && reward.quests_completed.length > 0;

  useEffect(() => {
    if (reward.level_up || chestJustOpened) playFanfare();
    else playFinish();
  }, [reward.level_up, chestJustOpened]);

  return (
    <section className="card celebrate relative grid gap-5 overflow-hidden" aria-label="Récompenses">
      <div className="confetti" aria-hidden>
        {CONFETTI.map((c, i) => (
          <i
            key={i}
            style={
              {
                left: `${c.left}%`,
                animationDelay: `${c.delay}s`,
                "--spin": `${c.spin}deg`,
                "--drift": `${c.drift}px`,
                background: `hsl(${c.hue} 70% 55%)`,
              } as CSSProperties
            }
          />
        ))}
      </div>
      <SoundToggle />

      <header className="grid justify-items-center gap-2 text-center">
        <p className="eyebrow">
          {label} · {lessonTitle}
        </p>
        <h2 className="celebrate-title font-display text-4xl font-bold sm:text-5xl">
          {perf?.title ?? "Bravo !"}
        </h2>
        {perf && (
          <p
            className="flex gap-2 text-4xl"
            aria-label={`${perf.stars} étoile${perf.stars > 1 ? "s" : ""} sur 3`}
          >
            {[1, 2, 3].map((n) => (
              <span
                key={n}
                aria-hidden
                className={n <= perf.stars ? "star-in" : "opacity-25 grayscale"}
                style={{ animationDelay: `${150 + n * 180}ms` }}
              >
                ⭐
              </span>
            ))}
          </p>
        )}
        {perf && <p className="text-zinc-600 dark:text-zinc-300">{perf.line}</p>}
      </header>

      <div className="grid justify-items-center gap-1 text-center">
        <p className="font-display text-5xl font-bold text-amber-600 tabular-nums" aria-live="polite">
          +{formatXp(xpShown)} XP
        </p>
        <ul className="flex flex-wrap justify-center gap-x-3 text-sm text-zinc-500">
          {reward.gains.map((g, i) => (
            <li key={i} className="rise-in" style={{ animationDelay: `${500 + i * 120}ms` }}>
              {g.label} +{g.amount}
            </li>
          ))}
          {reward.quest_xp > 0 && (
            <li
              className="rise-in font-semibold text-emerald-700 dark:text-emerald-400"
              style={{ animationDelay: `${500 + reward.gains.length * 120}ms` }}
            >
              Quêtes du jour +{reward.quest_xp}
            </li>
          )}
        </ul>
        {factor && (
          <p
            className="text-xs font-semibold text-amber-700 dark:text-amber-400"
            title="Niveau du cours et difficulté du module"
          >
            {factor}
          </p>
        )}
      </div>

      {reward.level_up && (
        <p className="level-up panel-ok flex items-center justify-center gap-3 text-center">
          <span className="text-4xl" aria-hidden>
            🎉
          </span>
          <span>
            <b className="font-display text-2xl">Niveau {player.level} !</b>
            <br />
            <span className="text-sm">
              Tu passes « {player.title} ». Continue, le prochain arrive à {formatXp(player.needed)} XP de
              plus.
            </span>
          </span>
        </p>
      )}

      <div className="grid gap-5 sm:grid-cols-3">
        <div className="grid content-start gap-1">
          <p className="text-sm text-zinc-500">Série</p>
          <p className="font-display text-3xl font-bold text-red-600">
            <span className={reward.streak_extended ? "flame inline-block" : "inline-block"} aria-hidden>
              🔥
            </span>{" "}
            {reward.streak.current} jour{reward.streak.current > 1 ? "s" : ""}
          </p>
          <p className="text-xs text-zinc-500">
            {reward.streak_extended ? "La série monte aujourd'hui !" : "Déjà comptée aujourd'hui."}
            {reward.streak.freezes > 0 &&
              ` ${reward.streak.freezes} gel${reward.streak.freezes > 1 ? "s" : ""} en réserve.`}
          </p>
        </div>
        <div className="grid content-start gap-1">
          <p className="text-sm text-zinc-500">Objectif du jour</p>
          <p className="font-display text-2xl font-bold">
            {reward.today.xp} / {reward.today.goal} XP
          </p>
          <GrowBar from={goalFrom} to={goalTo} delay={700} label="Objectif du jour" />
          {reward.goal_just_reached && <p className="stamp stamp-in mt-2 w-fit text-sm">Objectif atteint</p>}
        </div>
        <div className="grid content-start gap-1">
          <p className="text-sm text-zinc-500">Niveau {player.level}</p>
          <p className="font-display text-2xl font-bold text-indigo-700 dark:text-indigo-300">
            {player.title}
          </p>
          <GrowBar
            from={playerFrom}
            to={percentOf(player.into, player.needed)}
            delay={900}
            label={`Niveau ${player.level}`}
          />
          <p className="text-xs text-zinc-500">
            {formatXp(player.into)} / {formatXp(player.needed)} XP vers le niveau {player.level + 1}
          </p>
        </div>
      </div>

      {reward.quests.length > 0 && (
        <QuestList quests={reward.quests} justDone={reward.quests_completed} chest={chestJustOpened} />
      )}

      {reward.notions.length > 0 && (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-sm text-zinc-500">Notions :</span>
          {reward.notions.map((n) => (
            <span
              key={n.notion}
              className="flex items-center gap-1 text-sm"
              title={MASTERY_LABELS[n.mastery]}
            >
              {n.notion} <MasteryTag mastery={n.mastery} />
            </span>
          ))}
        </div>
      )}
      {reward.new_badges.map((b, i) => (
        <p
          key={b.code}
          className="panel-ok badge-in flex items-center gap-3"
          style={{ animationDelay: `${1200 + i * 250}ms` }}
        >
          <span className="text-4xl" aria-hidden>
            {b.icon}
          </span>
          <span>
            <b>Nouveau badge : {b.title}</b>
            <br />
            <span className="text-sm">{b.description}</span>
          </span>
        </p>
      ))}
      {reward.mistakes_fixed > 0 && (
        <p className="text-sm text-emerald-700 dark:text-emerald-400">
          🩹 {reward.mistakes_fixed} erreur{reward.mistakes_fixed > 1 ? "s" : ""} du carnet corrigée
          {reward.mistakes_fixed > 1 ? "s" : ""} !
        </p>
      )}
      {reward.new_mistakes > 0 && (
        <p className="text-sm text-zinc-600 dark:text-zinc-300">
          {reward.new_mistakes > 1
            ? `${reward.new_mistakes} exercices ratés rejoignent ton `
            : "1 exercice raté rejoint ton "}
          <Link href="/erreurs" className="underline">
            carnet d&apos;erreurs
          </Link>{" "}
          : {reward.new_mistakes > 1 ? "ils reviendront" : "il reviendra"} demain. Se tromper, c&apos;est la
          moitié du chemin.
        </p>
      )}
    </section>
  );
}

/** Quêtes du jour : avancement, tampon sur celles qui viennent d'être finies, coffre. */
export function QuestList({
  quests,
  justDone = [],
  chest = false,
}: {
  quests: Quest[];
  justDone?: string[];
  chest?: boolean;
}) {
  const summary = questSummary(quests);
  return (
    <div className="grid gap-2" aria-label="Quêtes du jour">
      <p className="flex items-baseline justify-between gap-2">
        <span className="font-sans text-sm font-bold tracking-wide text-zinc-500 uppercase">
          Quêtes du jour
        </span>
        <span className="text-sm text-zinc-500">
          {summary.done} / {summary.total}
        </span>
      </p>
      <ul className="grid gap-2">
        {quests.map((q) => {
          const fresh = justDone.includes(q.code);
          return (
            <li key={q.code} className={`flex items-center gap-3 ${fresh ? "badge-in" : ""}`}>
              <span className="text-2xl" aria-hidden>
                {q.done ? "✅" : q.icon}
              </span>
              <span className="grid flex-1 gap-1">
                <span
                  className={`text-sm font-semibold ${q.done ? "text-emerald-700 dark:text-emerald-400" : ""}`}
                >
                  {q.title}
                </span>
                <span className="bar h-1.5">
                  <span style={{ width: `${percentOf(q.progress, q.target)}%` }} />
                </span>
              </span>
              <span className="text-xs whitespace-nowrap text-zinc-500">
                {fresh ? (
                  <span className="stamp stamp-in text-xs">+{q.xp} XP</span>
                ) : (
                  `${q.progress}/${q.target}`
                )}
              </span>
            </li>
          );
        })}
      </ul>
      {summary.all && (
        <p className={`panel-ok flex items-center gap-3 text-sm ${chest ? "badge-in" : ""}`}>
          <span className={`text-3xl ${chest ? "chest" : ""}`} aria-hidden>
            🎁
          </span>
          <span>
            <b>Coffre du jour ouvert !</b> Les trois quêtes sont finies{chest ? " : +20 XP en plus." : "."} De
            nouvelles quêtes demain.
          </span>
        </p>
      )}
    </div>
  );
}
