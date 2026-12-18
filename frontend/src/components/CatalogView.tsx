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
        <h1 className="text-3xl font-bold tracking-tight">Catalogue</h1>
        <p className="text-zinc-600 dark:text-zinc-400">
          Des cours complets publiés par d&apos;autres élèves. Suis-en un : ta progression reste la tienne.
        </p>
        <div className="flex flex-wrap gap-2">
          <input
            aria-label="Rechercher"
            placeholder="Rechercher un sujet…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="flex-1 rounded-lg border-2 border-zinc-300 bg-transparent px-3 py-2 dark:border-zinc-700"
          />
          <select
            aria-label="Niveau de départ"
            value={level}
            onChange={(e) => setLevel(e.target.value as Level | "")}
            className="rounded-lg border-2 border-zinc-300 bg-transparent px-3 py-2 dark:border-zinc-700"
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
      {courses?.length === 0 && <p className="text-zinc-500">Aucun cours public ne correspond.</p>}
      <ul className="grid gap-3">
        {courses?.map((c) => (
          <li key={c.id} className="rounded-xl border border-zinc-200 p-4 dark:border-zinc-800">
            <Link href={`/courses/${c.id}`} className="text-lg font-semibold hover:text-indigo-600">
              {c.title}
            </Link>
            <p className="text-sm text-zinc-500">
              {levelRange(c.level, c.level_end)} · {c.levels_total} niveau{c.levels_total > 1 ? "x" : ""} ·{" "}
              {c.lessons_total} étapes
              {c.role === "owner" && " · ton cours"}
              {c.role === "reader" && " · dans tes cours"}
            </p>
            <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">{c.description}</p>
          </li>
        ))}
      </ul>
    </>
  );
}
