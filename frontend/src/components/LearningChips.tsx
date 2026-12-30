"use client";

import Link from "next/link";
import { useCallback, useEffect } from "react";
import { api } from "@/lib/api";
import { formatXp, LEARNING_EVENT } from "@/lib/learning";
import { useResource } from "@/lib/useResource";

/** Barre du haut (M02) : série de jours, XP et objectif du jour. Rechargée après chaque gain. */
export function LearningChips() {
  const { data, reload } = useResource(useCallback(() => api.getLearning(), []));
  useEffect(() => {
    window.addEventListener(LEARNING_EVENT, reload);
    return () => window.removeEventListener(LEARNING_EVENT, reload);
  }, [reload]);
  if (!data) return null;
  const { streak, today } = data;
  return (
    <span
      className="flex flex-wrap items-center gap-2 text-sm font-semibold whitespace-nowrap"
      aria-label="Ma progression"
    >
      <span
        className={`chip ${streak.active_today ? "text-red-600" : "text-zinc-500"}`}
        title={
          streak.active_today
            ? "Série de jours : déjà comptée aujourd'hui"
            : "Série de jours : termine une étape pour la faire monter"
        }
      >
        🔥 {streak.current}
      </span>
      <span
        className="chip text-amber-700"
        title={`XP gagnés en tout · niveau ${data.player.level} (${data.player.title}) : ${formatXp(data.player.into)} / ${formatXp(data.player.needed)} XP vers le suivant`}
      >
        ⭐ {formatXp(data.total_xp)}
        <span className="text-indigo-700 dark:text-indigo-300">· Niv. {data.player.level}</span>
      </span>
      <Link
        href="/erreurs"
        className={`chip ${today.reached ? "text-emerald-700" : ""}`}
        title={`Objectif du jour : ${today.xp} / ${today.goal} XP${data.mistakes_due ? ` · ${data.mistakes_due} erreur(s) à revoir` : ""}`}
      >
        {today.reached ? "✅" : "🎯"} {today.xp}/{today.goal}
        {data.mistakes_due > 0 && <span className="ml-1 text-red-600">· {data.mistakes_due} à revoir</span>}
      </Link>
    </span>
  );
}
