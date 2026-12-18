"use client";

import Link from "next/link";
import { useCallback } from "react";
import { api } from "@/lib/api";
import { earnedBadges, goalPercent } from "@/lib/learning";
import { useResource } from "@/lib/useResource";

/** Accueil (M02) : objectif du jour, série, erreurs à revoir et dernier tampon. */
export function LearningCards() {
  const { data } = useResource(useCallback(() => api.getLearning(), []));
  if (!data) return null;
  const percent = goalPercent(data.today);
  const last = earnedBadges(data.badges)[0];
  const earned = earnedBadges(data.badges).length;
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      <div className="card grid content-start gap-2">
        <h2 className="font-sans text-sm font-bold text-zinc-600 dark:text-zinc-400">Objectif du jour</h2>
        <p className="font-display text-3xl font-bold text-amber-600">
          {data.today.xp} / {data.today.goal} XP
        </p>
        <div className="bar" role="progressbar" aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100}>
          <span style={{ width: `${percent}%` }} />
        </div>
        <p className="text-sm text-zinc-500">
          {data.today.reached ? "Atteint, bravo !" : "Encore une leçon ou quelques révisions."}
        </p>
      </div>
      <div className="card grid content-start gap-2">
        <h2 className="font-sans text-sm font-bold text-zinc-600 dark:text-zinc-400">Série</h2>
        <p className="font-display text-3xl font-bold text-red-600">
          🔥 {data.streak.current} jour{data.streak.current > 1 ? "s" : ""}
        </p>
        <p className="text-sm text-zinc-500">
          {data.streak.freezes > 0
            ? `${data.streak.freezes} gel${data.streak.freezes > 1 ? "s" : ""} de série en réserve`
            : "Un gel tous les 7 jours d'affilée protège un jour manqué"}
          {data.streak.best > data.streak.current && ` · record : ${data.streak.best}`}
        </p>
      </div>
      <div className="card grid content-start gap-2">
        <h2 className="font-sans text-sm font-bold text-zinc-600 dark:text-zinc-400">
          À revoir aujourd&apos;hui
        </h2>
        <p className="font-display text-3xl font-bold text-indigo-600 dark:text-indigo-300">
          {data.mistakes_due} erreur{data.mistakes_due > 1 ? "s" : ""}
        </p>
        <p className="text-sm text-zinc-500">{data.mistakes_open} dans le carnet en tout</p>
        <Link href="/erreurs" className={`btn btn-sm w-fit ${data.mistakes_due ? "" : "btn-ghost"}`}>
          {data.mistakes_due ? "Lancer la révision" : "Ouvrir le carnet"}
        </Link>
      </div>
      <div className="card grid content-start gap-2">
        <h2 className="font-sans text-sm font-bold text-zinc-600 dark:text-zinc-400">Dernier tampon</h2>
        {last ? (
          <p className="flex items-center gap-2">
            <span className="text-3xl" aria-hidden>
              {last.icon}
            </span>
            <span>
              <b>{last.title}</b>
              <br />
              <span className="text-sm text-zinc-500">{last.description}</span>
            </span>
          </p>
        ) : (
          <p className="text-sm text-zinc-500">Termine une première leçon pour ton premier tampon.</p>
        )}
        <Link href="/profil#badges" className="text-sm font-semibold text-indigo-600">
          Mes badges ({earned}/{data.badges.length})
        </Link>
      </div>
    </div>
  );
}
