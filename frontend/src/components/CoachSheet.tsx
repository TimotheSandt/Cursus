"use client";

import { useState, type FormEvent } from "react";
import { api, type CoachSession } from "@/lib/api";
import { sheetTitle } from "@/lib/coach";
import { Markdown } from "./blocks/Markdown";
import { ErrorBox } from "./ErrorBox";

const IDEAS = ["Plus court", "Ajoute un exemple par partie", "Un tableau récapitulatif", "Plus de formules"];

/**
 * Fiche de révision de la séance (ASR-07) : écrite par l'assistant, modifiée en lui
 * demandant, enregistrée en PDF par l'impression du navigateur (« Enregistrer en PDF »).
 */
export function CoachSheet({
  session,
  courseTitle,
  onChange,
}: {
  session: CoachSession;
  courseTitle: string;
  onChange: (session: CoachSession) => void;
}) {
  const [request, setRequest] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const write = async (ask: string) => {
    if (busy) return;
    setBusy(ask ? "L'assistant modifie ta fiche…" : "L'assistant écrit ta fiche…");
    setError(null);
    try {
      onChange(await api.writeSheet(session.id, ask));
      setRequest("");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (request.trim()) void write(request.trim());
  };

  const download = () => {
    // Le titre de la page devient le nom du fichier proposé par « Enregistrer en PDF ».
    const previous = document.title;
    document.title = sheetTitle(courseTitle, session.scope);
    window.print();
    document.title = previous;
  };

  if (!session.sheet)
    return (
      <div className="card grid gap-3">
        <h2 className="text-xl font-bold">Ta fiche de révision</h2>
        <p className="text-sm text-zinc-600 dark:text-zinc-400">
          L&apos;assistant écrit une fiche d&apos;une à deux pages à partir de ton plan, des leçons et de
          cette séance : l&apos;essentiel d&apos;abord, tes pièges et points faibles, ce qu&apos;il faut
          savoir par cœur. Tu pourras la faire modifier, puis la télécharger en PDF.
        </p>
        <button
          type="button"
          className="btn btn-rust w-fit"
          disabled={Boolean(busy)}
          onClick={() => void write("")}
        >
          {busy ?? "Écrire ma fiche"}
        </button>
        {error && <ErrorBox message={error} />}
      </div>
    );

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center gap-2 print:hidden">
        <button type="button" className="btn btn-rust" onClick={download}>
          ⬇️ Télécharger en PDF
        </button>
        <button
          type="button"
          className="btn btn-ghost btn-sm"
          disabled={Boolean(busy)}
          onClick={() => void write("")}
        >
          Réécrire avec toute la séance
        </button>
      </div>
      <p className="text-xs text-zinc-500 print:hidden">
        Choisis « Enregistrer au format PDF » dans la fenêtre d&apos;impression.
      </p>
      <article className="card print-area reading grid gap-2" aria-label="Fiche de révision">
        <Markdown gfm>{session.sheet}</Markdown>
      </article>
      <form onSubmit={submit} className="card grid gap-2 print:hidden">
        <label htmlFor="demande-fiche" className="font-semibold">
          Demander une modification à l&apos;assistant
        </label>
        <div className="flex flex-wrap gap-2">
          {IDEAS.map((idea) => (
            <button
              key={idea}
              type="button"
              disabled={Boolean(busy)}
              onClick={() => void write(idea)}
              className="rounded-full border border-indigo-300 px-3 py-1 text-sm text-indigo-700 hover:bg-indigo-50 dark:border-indigo-800 dark:text-indigo-300 dark:hover:bg-indigo-950"
            >
              {idea}
            </button>
          ))}
        </div>
        <div className="flex flex-wrap gap-2">
          <input
            id="demande-fiche"
            className="input min-w-0 flex-1"
            value={request}
            maxLength={2000}
            onChange={(e) => setRequest(e.target.value)}
            placeholder="Ex. : ajoute la méthode pour calculer R, enlève la partie sur l'histoire"
          />
          <button type="submit" className="btn" disabled={Boolean(busy) || !request.trim()}>
            Modifier
          </button>
        </div>
        {busy && (
          <p className="text-sm text-zinc-500" role="status">
            {busy}
          </p>
        )}
        {error && <ErrorBox message={error} />}
      </form>
    </div>
  );
}
