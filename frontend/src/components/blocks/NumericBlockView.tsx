"use client";

import { useState } from "react";
import { checkNumeric, parseNumber } from "@/lib/answers";
import type { NumericBlock } from "@/lib/blocks";
import { buttonClass, Feedback, type ExerciseProps } from "./Feedback";
import { Markdown } from "./Markdown";

export function NumericBlockView({ block, onAnswered }: ExerciseProps<NumericBlock>) {
  const [value, setValue] = useState("");
  const [checked, setChecked] = useState(false);
  const correct = checkNumeric(value, block.answer, block.tolerance);

  return (
    <div>
      <Markdown>{block.prompt}</Markdown>
      <form
        className="mt-3 flex items-center gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (checked || parseNumber(value) === null) return;
          setChecked(true);
          onAnswered(correct);
        }}
      >
        <input
          inputMode="decimal"
          aria-label="Ta réponse"
          value={value}
          disabled={checked}
          onChange={(e) => setValue(e.target.value)}
          className="w-40 rounded-lg border-2 border-zinc-300 bg-transparent px-3 py-2 dark:border-zinc-700"
        />
        {block.unit && <span>{block.unit}</span>}
        {!checked && (
          <button type="submit" className={buttonClass} disabled={parseNumber(value) === null}>
            Vérifier
          </button>
        )}
      </form>
      {checked && (
        <Feedback
          correct={correct}
          explanation={`${correct ? "" : `Réponse attendue : **${block.answer}${block.unit ? ` ${block.unit}` : ""}**.\n\n`}${block.explanation}`}
        />
      )}
    </div>
  );
}
