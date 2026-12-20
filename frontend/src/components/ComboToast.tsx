"use client";

import { comboMessage } from "@/lib/motivation";

/**
 * Bulle « 3 d'affilée, ça chauffe ! » après une bonne réponse (MEC-14). Remontée avec une
 * nouvelle `key` à chaque réponse, elle rejoue son animation puis s'efface d'elle-même.
 */
export function ComboToast({ combo }: { combo: number }) {
  const message = comboMessage(combo);
  if (!message) return null;
  return (
    <p
      role="status"
      className="combo-toast chip bg-amber-100 px-4 py-2 text-base font-bold text-amber-800 shadow-lg dark:bg-amber-900 dark:text-amber-100"
    >
      🔥 {message}
    </p>
  );
}
