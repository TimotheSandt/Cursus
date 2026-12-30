"use client";

import { useState } from "react";
import { quizOrders } from "@/lib/answers";
import type { QuizBlock } from "@/lib/blocks";
import { buttonClass, Feedback, type ExerciseProps } from "./Feedback";
import { Markdown } from "./Markdown";

/** `order` : ordre des choix, quand il est équilibré sur plusieurs QCM (leçon, test). */
export function QuizBlockView({
  block,
  onAnswered,
  order = quizOrders([block])[0],
}: ExerciseProps<QuizBlock> & { order?: number[] }) {
  const [selected, setSelected] = useState<number | null>(null);
  const [checked, setChecked] = useState(false);
  const correct = selected === block.correct_index;

  return (
    <div>
      <Markdown>{block.question}</Markdown>
      <div className="mt-3 grid gap-2">
        {order.map((i) => {
          const choice = block.choices[i];
          const state = !checked
            ? selected === i
              ? "border-indigo-500 bg-indigo-50 dark:bg-indigo-950"
              : "border-zinc-300 hover:border-indigo-400 dark:border-zinc-700"
            : i === block.correct_index
              ? "border-emerald-500 bg-emerald-50 dark:bg-emerald-950"
              : i === selected
                ? "border-amber-500 bg-amber-50 dark:bg-amber-950"
                : "border-zinc-200 opacity-60 dark:border-zinc-800";
          return (
            <button
              key={i}
              type="button"
              disabled={checked}
              onClick={() => setSelected(i)}
              className={`rounded-lg border-2 px-4 py-2 text-left transition ${state}`}
            >
              <Markdown>{choice}</Markdown>
            </button>
          );
        })}
      </div>
      {!checked ? (
        <button
          type="button"
          className={`${buttonClass} mt-3`}
          disabled={selected === null}
          onClick={() => {
            setChecked(true);
            onAnswered(correct, selected === null ? "" : block.choices[selected]);
          }}
        >
          Vérifier
        </button>
      ) : (
        <Feedback correct={correct} explanation={block.explanation} />
      )}
    </div>
  );
}
