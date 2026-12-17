import { Markdown } from "./Markdown";

export function Feedback({ correct, explanation }: { correct: boolean; explanation: string }) {
  return (
    <div
      role="status"
      className={`mt-3 rounded-lg border p-3 text-sm ${
        correct
          ? "border-emerald-300 bg-emerald-50 text-emerald-900 dark:border-emerald-800 dark:bg-emerald-950 dark:text-emerald-100"
          : "border-amber-300 bg-amber-50 text-amber-900 dark:border-amber-800 dark:bg-amber-950 dark:text-amber-100"
      }`}
    >
      <p className="mb-1 font-semibold">{correct ? "Bravo, c'est juste !" : "Pas tout à fait."}</p>
      <Markdown>{explanation}</Markdown>
    </div>
  );
}

export type ExerciseProps<B> = { block: B; onAnswered: (correct: boolean) => void };

export const buttonClass =
  "rounded-lg bg-indigo-600 px-4 py-2 font-medium text-white hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-40";
