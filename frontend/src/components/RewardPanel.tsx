"use client";

import Link from "next/link";
import { MASTERY_LABELS, type Reward } from "@/lib/api";
import { factorLabel, formatXp, goalPercent } from "@/lib/learning";
import { MasteryTag } from "./MasteryTag";

/** Récompenses de fin d'étape (maquette M12) : XP, série, objectif, notions, badges. */
export function RewardPanel({
  reward,
  lessonTitle,
  label = "Étape terminée",
}: {
  reward: Reward;
  lessonTitle: string;
  /** Début du surtitre (« Partie terminée » en culture G). */
  label?: string;
}) {
  const percent = goalPercent(reward.today);
  const factor = factorLabel(reward.factor);
  return (
    <section className="card pop grid gap-4" aria-label="Récompenses">
      <p className="eyebrow">
        {label} · {lessonTitle}
      </p>
      <div className="grid gap-4 sm:grid-cols-3">
        <div>
          <p className="text-sm text-zinc-500">XP gagnés</p>
          <p className="font-display text-4xl font-bold text-amber-600">+{formatXp(reward.xp)}</p>
          <ul className="text-xs text-zinc-500">
            {reward.gains.map((g, i) => (
              <li key={i}>
                {g.label} : +{g.amount}
              </li>
            ))}
          </ul>
          {factor && (
            <p
              className="mt-1 text-xs font-semibold text-amber-700"
              title="Niveau du cours et difficulté du module"
            >
              {factor}
            </p>
          )}
        </div>
        <div>
          <p className="text-sm text-zinc-500">Série</p>
          <p className="font-display text-4xl font-bold text-red-600">
            🔥 {reward.streak.current} jour{reward.streak.current > 1 ? "s" : ""}
          </p>
          <p className="text-xs text-zinc-500">
            {reward.streak_extended ? "La série monte aujourd'hui !" : "Déjà comptée aujourd'hui."}
            {reward.streak.freezes > 0 &&
              ` ${reward.streak.freezes} gel${reward.streak.freezes > 1 ? "s" : ""} en réserve.`}
          </p>
        </div>
        <div>
          <p className="text-sm text-zinc-500">Objectif du jour</p>
          <p className="font-display text-2xl font-bold">
            {reward.today.xp} / {reward.today.goal} XP
          </p>
          <div
            className="bar mt-1"
            role="progressbar"
            aria-valuenow={percent}
            aria-valuemin={0}
            aria-valuemax={100}
          >
            <span style={{ width: `${percent}%` }} />
          </div>
          {reward.goal_just_reached && <p className="stamp stamp-in mt-2 text-sm">Objectif atteint</p>}
        </div>
      </div>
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
      {reward.new_badges.map((b) => (
        <p key={b.code} className="panel-ok flex items-center gap-3">
          <span className="text-3xl" aria-hidden>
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
        <p className="text-sm text-emerald-700">
          🩹 {reward.mistakes_fixed} erreur{reward.mistakes_fixed > 1 ? "s" : ""} du carnet corrigée
          {reward.mistakes_fixed > 1 ? "s" : ""} !
        </p>
      )}
      {reward.new_mistakes > 0 && (
        <p className="text-sm text-zinc-600">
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
