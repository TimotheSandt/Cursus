"use client";

import { createContext, useContext } from "react";
import type { OpenAnswerGrade } from "@/lib/api";
import type { OpenAnswerBlock } from "@/lib/blocks";

/** Leçon d'où viennent les blocs affichés : une réponse ouverte se fait corriger par elle. */
const LessonIdContext = createContext<number | null>(null);

export const LessonIdProvider = LessonIdContext.Provider;

export function useLessonId(): number | null {
  return useContext(LessonIdContext);
}

/** Correction d'une question ouverte hors d'une leçon (séance avec l'assistant). */
export type Grader = (block: OpenAnswerBlock, answer: string) => Promise<OpenAnswerGrade>;
const GraderContext = createContext<Grader | null>(null);

export const GraderProvider = GraderContext.Provider;

export function useGrader(): Grader | null {
  return useContext(GraderContext);
}
