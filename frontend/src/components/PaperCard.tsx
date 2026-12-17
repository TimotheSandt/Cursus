import type { Paper } from "@/lib/api";
import { paperByline } from "@/lib/papers";

/** Carte d'un vrai papier : titre (lien), auteurs, année, résumé repliable, PDF libre. */
export function PaperCard({ paper, label, reason }: { paper: Paper; label?: string; reason?: string }) {
  return (
    <li className="grid gap-1 rounded-lg border border-zinc-200 p-3 text-sm dark:border-zinc-800">
      <p className="font-medium">
        {label && <span className="mr-1 text-indigo-600">{label}</span>}
        <a href={paper.url} target="_blank" rel="noopener noreferrer" className="hover:underline">
          {paper.title}
        </a>
        {paper.is_review && (
          <span className="ml-2 rounded bg-emerald-100 px-1.5 py-0.5 text-xs text-emerald-800 dark:bg-emerald-900 dark:text-emerald-100">
            synthèse
          </span>
        )}
      </p>
      <p className="text-xs text-zinc-500">{paperByline(paper)}</p>
      {reason && <p className="text-zinc-700 dark:text-zinc-300">{reason}</p>}
      <details>
        <summary className="cursor-pointer text-xs text-zinc-500">
          Résumé (en anglais le plus souvent)
        </summary>
        <p className="mt-1 text-zinc-600 dark:text-zinc-400">{paper.abstract}</p>
      </details>
      {paper.pdf_url && (
        <a
          href={paper.pdf_url}
          target="_blank"
          rel="noopener noreferrer"
          className="w-fit text-xs text-indigo-600 hover:underline"
        >
          📄 PDF en accès libre
        </a>
      )}
    </li>
  );
}
