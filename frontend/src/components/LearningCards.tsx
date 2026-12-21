"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import type { LearningStats } from "@/lib/api";
import { earnedBadges, formatXp, goalPercent } from "@/lib/learning";
import { percentOf } from "@/lib/motivation";

/**
 * Accueil (M02) : objectif du jour, série et erreurs à revoir, réunis dans une seule carte
 * en trois colonnes (une carte par chiffre faisait trop de cadres à l'écran).
 */
export function TodayCard({ data }: { data: LearningStats }) {
  const percent = goalPercent(data.today);
  // Sur téléphone aussi les trois chiffres restent côte à côte : les phrases d'explication
  // s'y cachent (`max-sm:hidden`), les unités rapetissent et un grand nombre passe à la ligne
  // dans sa colonne plutôt que de déborder sur la voisine.
  return (
    <section
      aria-label="Aujourd'hui"
      className="card grid grid-cols-3 divide-x divide-zinc-200 p-0 dark:divide-zinc-800"
    >
      <TodayCell label="Objectif du jour" short="Objectif">
        <p className="font-display text-xl font-bold break-words text-amber-600 sm:text-3xl">
          {data.today.xp} <span className="text-sm text-zinc-400 sm:text-xl">/ {data.today.goal} XP</span>
        </p>
        <div className="bar" role="progressbar" aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100}>
          <span style={{ width: `${percent}%` }} />
        </div>
        <p className="text-sm text-zinc-500 max-sm:hidden">
          {data.today.reached ? "Atteint, bravo !" : "Une leçon ou quelques révisions suffisent."}
        </p>
      </TodayCell>
      <TodayCell label="Série">
        <p className="font-display text-xl font-bold break-words text-red-600 sm:text-3xl">
          🔥 {data.streak.current}{" "}
          <span className="text-sm sm:text-3xl">jour{data.streak.current > 1 ? "s" : ""}</span>
        </p>
        <p className="text-sm text-zinc-500 max-sm:hidden">
          {data.streak.freezes > 0
            ? `${data.streak.freezes} gel${data.streak.freezes > 1 ? "s" : ""} de série en réserve`
            : "Un gel tous les 7 jours d'affilée protège un jour manqué."}
          {data.streak.best > data.streak.current && ` Record : ${data.streak.best}.`}
        </p>
      </TodayCell>
      <TodayCell label="À revoir aujourd'hui" short="À revoir">
        <p className="font-display text-xl font-bold break-words text-indigo-600 sm:text-3xl dark:text-indigo-300">
          {data.mistakes_due}{" "}
          <span className="text-sm sm:text-3xl">erreur{data.mistakes_due > 1 ? "s" : ""}</span>
        </p>
        <p className="text-sm text-zinc-500 max-sm:hidden">{data.mistakes_open} dans le carnet en tout</p>
        {data.cards_due > 0 && (
          <Link href="/cartes" className="text-sm font-semibold text-indigo-600 dark:text-indigo-300">
            🃏 {data.cards_due} carte{data.cards_due > 1 ? "s" : ""}
            <span className="max-sm:hidden"> de mémorisation à revoir</span>
          </Link>
        )}
        <Link href="/erreurs" className={`btn btn-sm w-fit ${data.mistakes_due ? "" : "btn-ghost"}`}>
          {data.mistakes_due ? (
            <>
              <span className="sm:hidden">Réviser</span>
              <span className="max-sm:hidden">Lancer la révision</span>
            </>
          ) : (
            <>
              <span className="sm:hidden">Carnet</span>
              <span className="max-sm:hidden">Ouvrir le carnet</span>
            </>
          )}
        </Link>
      </TodayCell>
    </section>
  );
}

/** Une colonne de la carte « Aujourd'hui » ; `short` : intitulé plus court sur téléphone. */
function TodayCell({ label, short, children }: { label: string; short?: string; children: ReactNode }) {
  return (
    <div className="grid min-w-0 content-start gap-2 px-3 py-4 sm:gap-3 sm:px-6 sm:py-6">
      <h2 className="font-sans text-xs font-bold tracking-wide text-zinc-500 uppercase sm:text-sm">
        {short ? (
          <>
            <span className="sm:hidden">{short}</span>
            <span className="max-sm:hidden">{label}</span>
          </>
        ) : (
          label
        )}
      </h2>
      {children}
    </div>
  );
}

/** Dernier tampon gagné et lien vers les badges. */
export function LastBadge({ data }: { data: LearningStats }) {
  const earned = earnedBadges(data.badges);
  const last = earned[0];
  return (
    <div className="grid gap-3">
      <h2 className="font-sans text-sm font-bold tracking-wide text-zinc-500 uppercase">Dernier tampon</h2>
      {last ? (
        <p className="flex items-center gap-3">
          <span className="text-4xl" aria-hidden>
            {last.icon}
          </span>
          <span>
            <b>{last.title}</b>
            <br />
            <span className="text-sm text-zinc-500">{last.description}</span>
          </span>
        </p>
      ) : (
        <p className="text-sm text-zinc-500">Termine une première leçon pour gagner ton premier tampon.</p>
      )}
      <Link href="/profil#badges" className="text-sm font-semibold text-indigo-600 dark:text-indigo-300">
        Voir mes badges ({earned.length}/{data.badges.length}) →
      </Link>
    </div>
  );
}

/** Niveau du compte (MEC-11) : titre et XP vers le niveau suivant. */
export function PlayerCard({ data }: { data: LearningStats }) {
  const p = data.player;
  const percent = percentOf(p.into, p.needed);
  return (
    <div className="grid gap-2">
      <p className="flex items-baseline justify-between gap-2">
        <span className="font-display text-2xl font-bold">
          Niveau {p.level} · <span className="text-indigo-700 dark:text-indigo-300">{p.title}</span>
        </span>
      </p>
      <div
        className="bar"
        role="progressbar"
        aria-label="Vers le niveau suivant"
        aria-valuenow={percent}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <span style={{ width: `${percent}%` }} />
      </div>
      <p className="text-sm text-zinc-500">
        {formatXp(p.needed - p.into)} XP avant le niveau {p.level + 1}
      </p>
    </div>
  );
}
