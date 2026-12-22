"use client";

import { useCallback } from "react";
import { api } from "@/lib/api";
import { formatXp } from "@/lib/learning";
import { useResource } from "@/lib/useResource";

/** Badges et tampons (M12, M14) : obtenus en couleur, à gagner en gris avec leur condition. */
export function BadgesSection() {
  const { data } = useResource(useCallback(() => api.getBadges(), []));
  if (!data) return null;
  const earned = data.badges.filter((b) => b.earned_at).length;
  const notions = data.notions_mastered ?? 0;
  // Obtenus d'abord (dans leur ordre), puis ceux à gagner.
  const badges = [...data.badges.filter((b) => b.earned_at), ...data.badges.filter((b) => !b.earned_at)];
  return (
    <section id="badges" className="sheet">
      <h2 className="sheet-title">🏅 Badges et tampons</h2>
      <p className="text-sm text-zinc-500">
        {earned} sur {data.badges.length} · {formatXp(data.total_xp)} XP · record de série :{" "}
        {data.streak.best} jour
        {data.streak.best > 1 ? "s" : ""} · {notions} notion{notions > 1 ? "s" : ""} maîtrisée
        {notions > 1 ? "s" : ""}
      </p>
      <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {badges.map((b) => (
          <li
            key={b.code}
            className={`card flex items-center gap-3 !p-3 ${b.earned_at ? "" : "opacity-50 grayscale"}`}
            title={
              b.earned_at ? `Obtenu le ${new Date(b.earned_at).toLocaleDateString("fr-FR")}` : "À gagner"
            }
          >
            <span className="text-3xl" aria-hidden>
              {b.icon}
            </span>
            <span className="text-sm">
              <b>{b.title}</b>
              <br />
              <span className="text-zinc-500">{b.description}</span>
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
