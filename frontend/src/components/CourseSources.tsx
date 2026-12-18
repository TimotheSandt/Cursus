"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import { api, type CourseSource } from "@/lib/api";
import { paperByline } from "@/lib/papers";
import { sourceUsage, splitSources } from "@/lib/sources";
import { useResource } from "@/lib/useResource";

const TIER_LABEL = { essentielle: "⭐ Essentielle", pepite: "💎 Pépite" } as const;
// Leçons nommées sous une source (les autres sont comptées).
const SHOWN_LESSONS = 3;
const KIND_LABEL = { paper: "🔬 Papier", document: "📚 Document", web: "🌐 Page web" } as const;

function SourceItem({ source }: { source: CourseSource }) {
  const paper = source.paper;
  const lessons = [
    ...source.cited_in,
    ...source.suggested_in.filter((l) => !source.cited_in.some((c) => c.id === l.id)),
  ];
  const why = source.note ?? source.reasons[0] ?? null;
  return (
    <li className="grid gap-1 rounded-lg border border-zinc-200 p-3 text-sm dark:border-zinc-800">
      <p className="flex flex-wrap items-center gap-2 text-xs text-zinc-500">
        {source.tier !== "autre" && (
          <span className={`tag ${source.tier === "pepite" ? "tag-teal" : "tag-sun"}`}>
            {TIER_LABEL[source.tier]}
          </span>
        )}
        <span>{KIND_LABEL[source.kind]}</span>
        {paper?.is_review && <span className="tag tag-moss">synthèse</span>}
      </p>
      <p className="font-medium">
        {source.url ? (
          <a href={source.url} target="_blank" rel="noopener noreferrer" className="hover:underline">
            {source.title}
          </a>
        ) : (
          source.title
        )}
      </p>
      {paper && <p className="text-xs text-zinc-500">{paperByline(paper)}</p>}
      {why && <p className="text-zinc-700 dark:text-zinc-300">{why}</p>}
      <p className="text-xs text-zinc-500">
        {sourceUsage(source)}
        {lessons.slice(0, SHOWN_LESSONS).map((l) => (
          <span key={l.id}>
            {" · "}
            <Link href={`/lessons/${l.id}`} className="hover:underline">
              {l.title}
            </Link>
          </span>
        ))}
        {lessons.length > SHOWN_LESSONS && ` · +${lessons.length - SHOWN_LESSONS}`}
      </p>
      {paper && (
        <details>
          <summary className="cursor-pointer text-xs text-zinc-500">
            Résumé (en anglais le plus souvent)
          </summary>
          <p className="mt-1 text-zinc-600 dark:text-zinc-400">{paper.abstract}</p>
        </details>
      )}
      {paper?.pdf_url && (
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

/**
 * « Sources » de la page d'un cours : papiers scientifiques, documents et pages web, les
 * essentiels et les pépites d'abord ; les autres derrière un bandeau s'il y en a beaucoup.
 * `version` change quand de nouvelles leçons sont écrites (elles citent ou proposent des sources).
 */
export function CourseSources({
  courseId,
  owner,
  version,
}: {
  courseId: number;
  owner: boolean;
  version: number;
}) {
  // `version` (leçons écrites) : relire la liste quand le cours change, sans démonter la
  // section (la liste affichée, un classement en cours et son erreur sont gardés).
  const { data, error, setData } = useResource(
    // eslint-disable-next-line react-hooks/exhaustive-deps -- version : signal de relecture
    useCallback(() => api.getCourseSources(courseId), [courseId, version]),
  );
  const [pending, setPending] = useState(false);
  const [rankError, setRankError] = useState<string | null>(null);

  if (error) return <p className="text-sm text-red-600">Sources indisponibles : {error}</p>;
  if (!data || data.sources.length === 0) return null;
  const { shown, folded } = splitSources(data.sources);

  const rank = async () => {
    setPending(true);
    setRankError(null);
    try {
      setData(await api.rankCourseSources(courseId));
    } catch (e) {
      setRankError(e instanceof Error ? e.message : String(e));
    } finally {
      setPending(false);
    }
  };

  return (
    <section aria-labelledby="sources" className="grid gap-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="sources" className="text-xl font-bold">
          Sources et papiers scientifiques
        </h2>
        <p className="text-xs text-zinc-500">
          {data.ranked_by
            ? `Classées par ${data.ranked_by}`
            : "Classées par nombre de leçons qui s'en servent"}
        </p>
      </div>
      <ul className="grid gap-2">
        {shown.map((s) => (
          <SourceItem key={s.key} source={s} />
        ))}
      </ul>
      {folded.length > 0 && (
        <details className="group rounded-lg border border-dashed border-zinc-300 dark:border-zinc-700">
          <summary className="cursor-pointer list-none px-3 py-2 text-sm text-zinc-600 select-none dark:text-zinc-400">
            <span className="inline-block transition-transform group-open:rotate-90" aria-hidden>
              ▸
            </span>{" "}
            <span className="group-open:hidden">Voir les {folded.length} autres sources</span>
            <span className="hidden group-open:inline">Masquer les {folded.length} autres sources</span>
          </summary>
          <ul className="grid gap-2 px-3 pb-3">
            {folded.map((s) => (
              <SourceItem key={s.key} source={s} />
            ))}
          </ul>
        </details>
      )}
      {owner && (
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <button type="button" onClick={rank} disabled={pending} className="btn btn-ghost btn-sm">
            {pending ? "Classement…" : data.ranked_by ? "Reclasser avec l'IA" : "Classer avec l'IA"}
          </button>
          <span className="text-zinc-500">
            L&apos;IA les reclasse seule quand de nouvelles sources arrivent : essentielles et pépites
            (intéressantes même si moins importantes).
          </span>
        </div>
      )}
      {rankError && <p className="text-sm text-red-600">{rankError}</p>}
    </section>
  );
}
