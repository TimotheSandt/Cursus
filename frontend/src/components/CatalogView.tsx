"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { api, type Level, LEVEL_LABELS, levelRange } from "@/lib/api";
import { useResource } from "@/lib/useResource";
import { ErrorBox } from "./ErrorBox";

/** Catalogue public : cours complets publiés par leurs auteurs. */
export function CatalogView() {
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState("");
  const [level, setLevel] = useState<Level | "">("");
  useEffect(() => {
    const timer = setTimeout(() => setSearch(query.trim()), 300);
    return () => clearTimeout(timer);
  }, [query]);
  const {
    data: courses,
    error,
    reload,
  } = useResource(useCallback(() => api.catalog(search, level), [search, level]));

  return (
    <>
      <header className="grid gap-3">
        <p className="eyebrow">Les cours des autres explorateurs</p>
        <h1 className="text-4xl font-bold">Catalogue</h1>
        <p className="text-zinc-600 dark:text-zinc-400">
          Des cours complets publiés par d&apos;autres élèves. Suis-en un : ta progression reste la tienne.
        </p>
        <div className="flex flex-wrap gap-2">
          <input
            aria-label="Rechercher"
            placeholder="Rechercher un sujet…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="flex-1 input"
          />
          <select
            aria-label="Niveau de départ"
            value={level}
            onChange={(e) => setLevel(e.target.value as Level | "")}
            className="input"
          >
            <option value="">Tous niveaux</option>
            {(Object.keys(LEVEL_LABELS) as Level[]).map((l) => (
              <option key={l} value={l}>
                À partir de : {LEVEL_LABELS[l]}
              </option>
            ))}
          </select>
        </div>
      </header>
      {error && <ErrorBox message={error} onRetry={reload} />}
      {courses === null && !error && <p className="text-zinc-500">Chargement…</p>}
      {courses?.length === 0 && (
        <div className="card grid justify-items-start gap-3">
          <p className="text-zinc-500">
            {search || level ? "Aucun cours public ne correspond." : "Aucun cours public pour l'instant."}
          </p>
          <Link
            href={search ? `/nouveau?sujet=${encodeURIComponent(search)}` : "/nouveau"}
            className="btn btn-sm"
          >
            {search ? `Créer un cours sur « ${search} »` : "Créer un cours"}
          </Link>
        </div>
      )}
      <ul className="grid gap-3 md:grid-cols-2">
        {courses?.map((c) => (
          <li key={c.id} className="card grid content-start gap-1">
            <Link
              href={`/courses/${c.id}`}
              className="font-display text-xl font-bold text-indigo-600 hover:underline dark:text-indigo-300"
            >
              {c.title}
            </Link>
            <p className="text-sm text-zinc-500">
              {levelRange(c.level, c.level_end)} · {c.levels_total} niveau{c.levels_total > 1 ? "x" : ""} ·{" "}
              {c.steps_total} étapes
              {!!c.paths?.length && ` · ${c.paths.length} chemins au choix`}
              {c.role === "owner" && " · ton cours"}
              {c.role === "author" && " · co-auteur"}
              {c.role === "reader" && " · dans tes cours"}
            </p>
            <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">{c.description}</p>
          </li>
        ))}
      </ul>
    </>
  );
}
