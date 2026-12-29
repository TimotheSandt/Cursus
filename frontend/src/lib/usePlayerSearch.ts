"use client";

import { useEffect, useState } from "react";
import { api } from "./api";

/** Pseudos qui commencent par le texte tapé ; `names` vaut null tant que la réponse manque. */
export function usePlayerSearch(query: string): {
  typed: string;
  names: string[] | null;
  error: string | null;
} {
  const typed = query.trim();
  const [found, setFound] = useState<{ query: string; names: string[]; error: string | null } | null>(null);
  useEffect(() => {
    if (typed.length < 2) return;
    let stopped = false;
    const done = (names: string[], error: string | null) => {
      if (!stopped) setFound({ query: typed, names, error });
    };
    const timer = setTimeout(() => {
      api.searchPlayers(typed).then(
        (names) => done(names, null),
        (e: unknown) => done([], e instanceof Error ? e.message : String(e)),
      );
    }, 250);
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [typed]);
  const current = typed.length >= 2 && found?.query === typed ? found : null;
  return { typed, names: current && !current.error ? current.names : null, error: current?.error ?? null };
}
