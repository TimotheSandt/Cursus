"use client";

import Link from "next/link";
import { useCallback } from "react";
import { api } from "@/lib/api";
import { useResource } from "@/lib/useResource";
import { ErrorBox } from "./ErrorBox";
import { RevisionTabs } from "./RevisionTabs";

/** Tous les paquets de cartes du compte, avec ce qui est à revoir. */
export function DecksView() {
  const { data, error, reload } = useResource(useCallback(() => api.listDecks(), []));
  const courses = useResource(useCallback(() => api.listCourses(), []));

  if (error) return <ErrorBox message={error} onRetry={reload} />;
  if (!data) return <p className="text-zinc-500">Chargement…</p>;
  const withDeck = new Set(data.decks.map((d) => d.course_id));
  const without = (courses.data ?? []).filter((c) => !withDeck.has(c.id) && c.lessons_generated > 0);

  return (
    <>
      <RevisionTabs current="cartes" />
      <header className="grid gap-1">
        <p className="eyebrow">Retenir l&apos;essentiel</p>
        <h1 className="text-4xl font-bold">Cartes de mémorisation</h1>
        <p className="text-zinc-500">
          {data.due
            ? `${data.due} carte${data.due > 1 ? "s" : ""} à revoir aujourd'hui.`
            : "Rien à revoir pour l'instant : les cartes reviennent au bon moment."}
        </p>
      </header>

      {data.decks.length === 0 && (
        <p className="card text-zinc-500">
          Aucun paquet pour l&apos;instant. Ouvre un cours puis « Cartes de mémorisation » : l&apos;IA écrit
          les cartes de ses leçons, et tu peux ajouter les tiennes.
        </p>
      )}
      <ul className="grid gap-3 sm:grid-cols-2">
        {data.decks.map((d) => (
          <li key={d.course_id} className="card grid gap-2">
            <h2 className="text-xl font-bold">{d.course_title}</h2>
            <p className="text-sm text-zinc-500">
              {d.total} carte{d.total > 1 ? "s" : ""} · {d.known} maîtrisée{d.known > 1 ? "s" : ""} · {d.new}{" "}
              nouvelle
              {d.new > 1 ? "s" : ""}
            </p>
            <Link
              href={`/courses/${d.course_id}/cartes`}
              className={`btn btn-sm w-fit ${d.due || d.new ? "btn-rust" : "btn-ghost"}`}
            >
              {d.due
                ? `Revoir ${d.due} carte${d.due > 1 ? "s" : ""}`
                : d.new
                  ? "Apprendre de nouvelles cartes"
                  : "Ouvrir le paquet"}
            </Link>
          </li>
        ))}
      </ul>

      {without.length > 0 && (
        <section className="grid gap-2" aria-labelledby="sans-cartes">
          <h2 id="sans-cartes" className="text-lg font-bold">
            Cours sans cartes
          </h2>
          <ul className="flex flex-wrap gap-2">
            {without.map((c) => (
              <li key={c.id}>
                <Link href={`/courses/${c.id}/cartes`} className="chip">
                  ＋ {c.title}
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}
