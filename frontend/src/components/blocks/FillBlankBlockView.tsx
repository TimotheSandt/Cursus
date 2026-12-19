"use client";

import { useState } from "react";
import { checkFillBlank } from "@/lib/answers";
import type { FillBlankBlock } from "@/lib/blocks";
import { buttonClass, Feedback, type ExerciseProps } from "./Feedback";

export function FillBlankBlockView({ block, onAnswered }: ExerciseProps<FillBlankBlock>) {
  const [value, setValue] = useState("");
  const [checked, setChecked] = useState(false);
  const correct = checkFillBlank(value, block.answers);
  const [before, after] = block.prompt.split("___");

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (checked || !value.trim()) return;
        setChecked(true);
        onAnswered(correct, value.trim());
      }}
    >
      <p className="leading-loose">
        {before}
        <input
          aria-label="Mot manquant"
          value={value}
          disabled={checked}
          onChange={(e) => setValue(e.target.value)}
          className="mx-1 w-40 border-b-2 border-indigo-400 bg-transparent px-1 text-center focus:outline-none"
        />
        {after}
      </p>
      {!checked ? (
        <button type="submit" className={`${buttonClass} mt-3`} disabled={!value.trim()}>
          Vérifier
        </button>
      ) : (
        <Feedback
          correct={correct}
          explanation={`${correct ? "" : `Réponse attendue : **${block.answers[0]}**.\n\n`}${block.explanation}`}
        />
      )}
    </form>
  );
}
