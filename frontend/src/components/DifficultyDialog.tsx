"use client";

import { useEffect, useRef } from "react";
import { type Difficulty, difficultyChoices, type QuizRequest, requestTitle } from "@/lib/culture";

/** Difficulté d'un quiz, demandée au moment de le lancer (CUL-24) : un choix lance la partie. */
export function DifficultyDialog({
  request,
  onClose,
  onStart,
}: {
  /** Partie demandée ; `difficulty` : choix de la partie précédente, proposé d'office. */
  request: QuizRequest;
  onClose: () => void;
  onStart: (request: QuizRequest) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const first = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const el = dialog.current;
    el?.showModal();
    first.current?.focus();
    return () => el?.close();
  }, []);
  const choices = difficultyChoices(request.kind);
  const usual = request.difficulty ?? choices[0].value;
  const start = (difficulty: Difficulty) => {
    onClose();
    onStart({ ...request, difficulty });
  };

  return (
    <dialog
      ref={dialog}
      aria-labelledby="difficulte"
      className="card m-auto w-[min(28rem,calc(100vw-2rem))] text-inherit backdrop:bg-black/50"
      // Échap : le navigateur ferme la fenêtre lui-même.
      onCancel={onClose}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="grid gap-4">
        <div className="grid gap-1">
          <p className="eyebrow">{requestTitle(request)}</p>
          <h2 id="difficulte" className="text-2xl font-bold">
            Quelle difficulté ?
          </h2>
        </div>
        <div className="grid gap-2">
          {choices.map((c) => (
            <button
              key={c.value}
              type="button"
              ref={c.value === usual ? first : undefined}
              className="grid gap-0.5 rounded-2xl border-2 border-zinc-300 px-4 py-3 text-left hover:border-indigo-500 focus-visible:border-indigo-500 dark:border-zinc-700"
              onClick={() => start(c.value)}
            >
              <span className="font-bold">
                {c.icon} {c.label}
              </span>
              <span className="text-sm text-zinc-500">{c.hint}</span>
            </button>
          ))}
        </div>
        <button type="button" className="btn btn-ghost btn-sm w-fit" onClick={onClose}>
          Annuler
        </button>
      </div>
    </dialog>
  );
}
