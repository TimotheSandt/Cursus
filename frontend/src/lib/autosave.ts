"use client";

import { useEffect, useState } from "react";

/** Où en est l'enregistrement automatique d'un réglage. */
export type SaveStatus = "idle" | "pending" | "saving" | "saved" | "error";

/** Rien n'attend ni ne part : le formulaire peut reprendre les réglages enregistrés. */
export function isSettled(status: SaveStatus): boolean {
  return status !== "pending" && status !== "saving";
}

/** Délai avant d'enregistrer un champ tapé au clavier (ms) ; un choix s'enregistre tout de suite. */
export const TYPING_DELAY = 700;

type Timers = {
  set: (fn: () => void, ms: number) => unknown;
  clear: (id: unknown) => void;
};

/**
 * Enregistre la dernière valeur demandée après un délai ; une nouvelle demande pendant le délai
 * remplace la précédente. Un enregistrement en cours n'est jamais doublé : la valeur arrivée
 * entre-temps part juste après. `onStatus` suit l'état.
 */
export function createAutoSaver<T>(
  onStatus: (status: SaveStatus) => void,
  timers: Timers = { set: (fn, ms) => setTimeout(fn, ms), clear: (id) => clearTimeout(id as number) },
) {
  let timer: unknown = null;
  let waiting: { value: T; save: (value: T) => Promise<boolean> } | null = null;
  let running = false;

  const flush = async () => {
    timer = null;
    if (running || waiting === null) return;
    const { value, save } = waiting;
    waiting = null;
    running = true;
    onStatus("saving");
    let ok = false;
    try {
      ok = await save(value);
    } catch {
      ok = false;
    }
    running = false;
    // Une valeur arrivée pendant l'enregistrement : elle part maintenant, ou à la fin de son délai.
    if (timer !== null) return;
    if (waiting !== null) {
      void flush();
      return;
    }
    onStatus(ok ? "saved" : "error");
  };

  return {
    /** Demande d'enregistrer `value` avec `save` dans `delay` ms (0 : tout de suite). */
    schedule(value: T, save: (value: T) => Promise<boolean>, delay = 0) {
      waiting = { value, save };
      if (timer !== null) timers.clear(timer);
      onStatus("pending");
      timer = timers.set(() => void flush(), delay);
    },
    /** Abandonne ce qui attend encore (valeur devenue invalide). */
    cancel() {
      if (timer !== null) timers.clear(timer);
      timer = null;
      waiting = null;
      if (!running) onStatus("idle");
    },
    /** Envoie tout de suite ce qui attend son délai (le composant disparaît). */
    flushNow() {
      if (timer === null) return;
      timers.clear(timer);
      void flush();
    },
  };
}

/** Enregistrement automatique dans un composant : `schedule(valeur, délai)` et l'état. */
export function useAutoSave<T>(save: (value: T) => Promise<boolean>) {
  const [status, setStatus] = useState<SaveStatus>("idle");
  const [saver] = useState(() => createAutoSaver<T>(setStatus));
  // En quittant la page ou si le formulaire repart de zéro, la saisie en attente part quand même.
  useEffect(() => () => saver.flushNow(), [saver]);
  return {
    schedule: (value: T, delay = 0) => saver.schedule(value, save, delay),
    cancel: saver.cancel,
    status,
  };
}

/** Texte de l'état, pour l'afficher près des réglages. */
export function saveStatusText(status: SaveStatus): string {
  switch (status) {
    case "pending":
    case "saving":
      return "Enregistrement…";
    case "saved":
      return "✓ Enregistré";
    case "error":
      return "⚠️ Pas enregistré";
    default:
      return "Enregistré automatiquement";
  }
}
