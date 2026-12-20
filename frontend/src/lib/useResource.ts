"use client";

import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";

type ResourceState<T> = { data: T | null; error: string | null; loading: boolean };

/**
 * Charge une donnée asynchrone ; `reload()` relance le chargement.
 * Les mises à jour d'état se font dans les callbacks de la promesse, jamais directement
 * dans l'effet.
 */
export function useResource<T>(fetcher: () => Promise<T>) {
  const [state, setState] = useState<ResourceState<T>>({ data: null, error: null, loading: true });
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let cancelled = false;
    fetcher().then(
      (data) => !cancelled && setState({ data, error: null, loading: false }),
      (e: unknown) =>
        !cancelled &&
        setState((s) => ({ ...s, error: e instanceof Error ? e.message : String(e), loading: false })),
    );
    return () => {
      cancelled = true;
    };
  }, [fetcher, version]);

  const reload = useCallback(() => {
    setState((s) => ({ ...s, error: null, loading: true }));
    setVersion((v) => v + 1);
  }, []);
  // Accepte aussi une mise à jour à partir de la dernière valeur (deux réponses coup sur coup).
  const setData = useCallback(
    (data: T | ((previous: T | null) => T)) =>
      setState((s) => ({
        data: typeof data === "function" ? (data as (previous: T | null) => T)(s.data) : data,
        error: null,
        loading: false,
      })),
    [],
  );

  return { ...state, reload, setData };
}

/** Relance `reload` toutes les `ms` millisecondes tant que `active` est vrai. */
export function usePolling(active: boolean, reload: () => void, ms = 2500) {
  useEffect(() => {
    if (!active) return;
    const timer = setInterval(reload, ms);
    return () => clearInterval(timer);
  }, [active, reload, ms]);
}

/**
 * Appelle `reset` quand la page est cachée. Next garde les pages quittées (Activity) : sans
 * cela, un bouton « Préparation… » qui a mené à une autre page resterait grisé au retour.
 * Les données de `useResource` se rechargent d'elles-mêmes au retour (l'effet est relancé).
 */
export function useResetOnHide(reset: () => void) {
  const latest = useRef(reset);
  useLayoutEffect(() => {
    latest.current = reset;
  });
  useLayoutEffect(() => () => latest.current(), []);
}
