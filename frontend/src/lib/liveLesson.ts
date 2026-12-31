/**
 * Leçon modifiée pendant qu'on la lit (suggestion appliquée) : on garde sa place et ses
 * réponses. Les blocs identiques sont suivis, même décalés ; les autres sont nouveaux.
 */

import type { Block } from "./blocks";

export type Answers = Record<number, { correct: boolean; given: string }>;

export type Reading = {
  blocks: Block[];
  /** Identité de chaque bloc : gardée tant qu'il ne change pas (état des exercices). */
  ids: number[];
  /** Blocs changés ou ajoutés depuis l'ouverture de la leçon. */
  fresh: number[];
  revealed: number;
  answers: Answers;
};

export function startReading(blocks: Block[]): Reading {
  return { blocks, ids: blocks.map((_, i) => i), fresh: [], revealed: 1, answers: {} };
}

export function sameBlocks(a: Block[], b: Block[]): boolean {
  return a === b || JSON.stringify(a) === JSON.stringify(b);
}

export function followUpdate(reading: Reading, blocks: Block[]): Reading {
  const waiting = new Map<string, number[]>();
  reading.blocks.forEach((block, i) => {
    const key = JSON.stringify(block);
    waiting.set(key, [...(waiting.get(key) ?? []), i]);
  });
  let nextId = Math.max(-1, ...reading.ids) + 1;
  const origins = blocks.map((block) => waiting.get(JSON.stringify(block))?.shift() ?? null);
  const ids = origins.map((old) => (old === null ? nextId++ : reading.ids[old]));
  const answers: Answers = {};
  origins.forEach((old, i) => {
    if (old !== null && old in reading.answers) answers[i] = reading.answers[old];
  });
  // Visible jusqu'au premier bloc qui ne l'était pas encore.
  const hidden = origins.findIndex((old) => old !== null && old >= reading.revealed);
  const all = reading.revealed >= reading.blocks.length;
  const revealed = all
    ? blocks.length
    : hidden >= 0
      ? Math.max(1, hidden)
      : Math.min(reading.revealed, blocks.length);
  return {
    blocks,
    ids,
    fresh: ids.filter((id, i) => origins[i] === null || reading.fresh.includes(id)),
    revealed,
    answers,
  };
}
