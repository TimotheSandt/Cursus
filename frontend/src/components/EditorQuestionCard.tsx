import type { ReactNode } from "react";
import { DIFFICULTY_LABELS, THEME_INFO } from "@/lib/culture";
import type { EditorQuestion } from "@/lib/editor";
import { HumanTag } from "./HumanTag";

/** Une question avec sa réponse, pour qui la choisit ou la modifie. */
export function EditorQuestionCard({
  question: q,
  number,
  children,
}: {
  question: EditorQuestion;
  number?: number;
  /** Boutons. */
  children?: ReactNode;
}) {
  return (
    <div className={`grid gap-2 ${q.hidden ? "opacity-60" : ""}`}>
      <p className="font-semibold break-words">
        {number !== undefined && `${number}. `}
        {q.question}
      </p>
      <div className="flex flex-wrap items-center gap-2 text-sm text-zinc-500">
        <span className="tag">{DIFFICULTY_LABELS[q.difficulty]}</span>
        {q.human && <HumanTag />}
        <span>
          {[THEME_INFO[q.theme]?.label, q.subject, q.hidden && "retirée des parties"]
            .filter(Boolean)
            .join(" · ")}
        </span>
      </div>
      <details className="text-sm">
        <summary className="cursor-pointer break-words">Réponse : {q.choices[q.correct_index]}</summary>
        <div className="mt-2 grid gap-2">
          <ul className="grid gap-1">
            {q.choices.map((c, i) => (
              <li key={i} className={i === q.correct_index ? "font-semibold" : "text-zinc-500"}>
                {i === q.correct_index ? "✓ " : "· "}
                {c}
              </li>
            ))}
          </ul>
          <p className="break-words">{q.explanation}</p>
        </div>
      </details>
      {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
    </div>
  );
}

export function SmallButton(props: {
  children: ReactNode;
  disabled?: boolean;
  pressed?: boolean;
  label?: string;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      className="btn btn-ghost btn-sm"
      disabled={props.disabled}
      aria-pressed={props.pressed}
      aria-label={props.label}
      onClick={props.onClick}
    >
      {props.children}
    </button>
  );
}
