"use client";

import { createContext, useContext } from "react";

/** Leçon d'où viennent les blocs affichés : une réponse ouverte se fait corriger par elle. */
const LessonIdContext = createContext<number | null>(null);

export const LessonIdProvider = LessonIdContext.Provider;

export function useLessonId(): number | null {
  return useContext(LessonIdContext);
}
