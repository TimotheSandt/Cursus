import { Markdown } from "./Markdown";

export function Feedback({ correct, explanation }: { correct: boolean; explanation: string }) {
  return (
    <div role="status" className={`pop mt-3 text-sm ${correct ? "panel-ok" : "panel-ko"}`}>
      <div className="mb-1 flex items-center gap-3">
        {correct && <span className="stamp stamp-in">Juste</span>}
        <p className="font-display text-lg font-bold">
          {correct ? "Bravo, c'est juste !" : "Pas encore. Jamais grave : relis l'explication."}
        </p>
      </div>
      <Markdown>{explanation}</Markdown>
    </div>
  );
}

/** `given` : la réponse donnée, en texte (pour le carnet d'erreurs). */
export type OnAnswered = (correct: boolean, given?: string) => void;
export type ExerciseProps<B> = { block: B; onAnswered: OnAnswered };

/** Bouton principal « en relief » du style carnet (voir `.btn` dans globals.css). */
export const buttonClass = "btn";
