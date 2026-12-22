"use client";

import { useCallback, useRef, useState, type FormEvent } from "react";
import { api, type CoachSession, type SheetDoc } from "@/lib/api";
import { sheetTitle } from "@/lib/coach";
import { pdfName } from "@/lib/sheet";
import { buildSheetPdf, downloadBlob } from "@/lib/sheetPdf";
import { useResource } from "@/lib/useResource";
import { Markdown } from "./blocks/Markdown";
import { ErrorBox } from "./ErrorBox";
import { SheetPaper } from "./SheetPaper";

const IDEAS = ["Plus court", "Ajoute un exemple par partie", "Un tableau récapitulatif", "Plus de formules"];

/** Aperçu des pages du PDF (affiché d'office) et téléchargement direct du fichier. */
function SheetPreview({ doc, name, course }: { doc: SheetDoc; name: string; course: string }) {
  const paper = useRef<HTMLDivElement>(null);
  const date = new Intl.DateTimeFormat("fr-FR", { dateStyle: "long" }).format(new Date());
  const build = useCallback(async () => {
    if (!paper.current) throw new Error("Fiche introuvable.");
    return buildSheetPdf(paper.current, `Cursus · ${doc.title}`);
  }, [doc]);
  const { data: pdf, error, reload } = useResource(build);

  return (
    <div className="grid gap-3">
      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          className="btn btn-rust"
          disabled={!pdf}
          onClick={() => pdf && downloadBlob(pdf.blob, pdfName(name))}
        >
          ⬇️ Télécharger le PDF
        </button>
        {pdf && (
          <span className="text-sm text-zinc-500">
            {pdf.pages.length} page{pdf.pages.length > 1 ? "s" : ""} A4
          </span>
        )}
      </div>
      {error && <ErrorBox message={`Mise en page impossible : ${error}`} onRetry={reload} />}
      {!pdf && !error && (
        <p className="text-sm text-zinc-500" role="status">
          Mise en page du PDF…
        </p>
      )}
      {pdf && (
        <div
          className="grid justify-items-center gap-4 rounded-xl bg-zinc-200 p-4 dark:bg-zinc-800"
          aria-label="Aperçu du PDF"
        >
          {pdf.pages.map((src, i) => (
            // eslint-disable-next-line @next/next/no-img-element -- image faite dans le navigateur
            <img
              key={src.length + i}
              src={src}
              alt={`Page ${i + 1} de la fiche`}
              className="w-full max-w-[794px] bg-white shadow-lg"
            />
          ))}
        </div>
      )}
      {/* Feuille dessinée hors de l'écran, d'où viennent les pages. */}
      <div aria-hidden className="pointer-events-none fixed top-0 -left-[10000px]">
        <SheetPaper ref={paper} doc={doc} course={course} date={date} />
      </div>
    </div>
  );
}

/**
 * Fiche de révision de la séance (ASR-07) : écrite par l'assistant en cases (coins, parties,
 * formules, par cœur, questions), modifiée en lui demandant ; aperçu du PDF affiché d'office
 * et PDF téléchargé directement.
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

  if (!session.sheet && !session.sheet_doc)
    return (
      <div className="card grid gap-3">
        <h2 className="text-xl font-bold">Ta fiche de révision</h2>
        <p className="text-sm text-zinc-600 dark:text-zinc-400">
          L&apos;assistant écrit une fiche d&apos;une à deux pages à partir de ton plan, des leçons et de
          cette séance : l&apos;essentiel d&apos;abord, tes pièges et points faibles, ce qu&apos;il faut
          savoir par cœur, avec une case en haut à gauche et une en haut à droite. Tu pourras la faire
          modifier, puis télécharger le PDF.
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
      {session.sheet_doc ? (
        <SheetPreview
          doc={session.sheet_doc}
          name={sheetTitle(courseTitle, session.scope)}
          course={courseTitle}
        />
      ) : (
        <>
          <p className="text-sm text-amber-700 dark:text-amber-400">
            Fiche écrite avant la mise en page PDF : fais-la réécrire pour l&apos;avoir en vraie fiche.
          </p>
          <article className="card reading grid gap-2" aria-label="Ancienne fiche de révision">
            <Markdown gfm>{session.sheet ?? ""}</Markdown>
          </article>
        </>
      )}
      <button
        type="button"
        className="btn btn-ghost btn-sm w-fit"
        disabled={Boolean(busy)}
        onClick={() => void write("")}
      >
        {session.sheet_doc ? "Réécrire avec toute la séance" : "Réécrire en fiche PDF"}
      </button>
      <form onSubmit={submit} className="card grid gap-2">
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
