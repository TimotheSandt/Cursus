"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import { api, type Mistake } from "@/lib/api";
import { dueText } from "@/lib/revisions";
import { useResource } from "@/lib/useResource";
import { ReviewSession } from "./MistakeReview";

/** Erreurs faites dans ce cours : une ligne et un bouton qui lance leur révision ici même. La
 * liste complète est dans le carnet d'erreurs. Rien tant que le cours n'a pas d'erreur. */
export function CourseMistakes({ courseId }: { courseId: number }) {
  const { data, reload } = useResource(useCallback(() => api.getMistakes(courseId), [courseId]));
  const [session, setSession] = useState<Mistake[] | null>(null);
  if (session)
    return (
      <ReviewSession
        mistakes={session}
        onDone={() => {
          setSession(null);
          reload();
        }}
      />
    );
  if (!data || data.due.length + data.later.length + data.fixed_total === 0) return null;

  return (
    <section className="card flex flex-wrap items-center gap-3" aria-labelledby="erreurs-titre">
      <div className="grid min-w-0 flex-1 basis-56 gap-0.5">
        <h2 id="erreurs-titre" className="font-sans text-base font-bold">
          🔁 Mes erreurs dans ce cours
        </h2>
        <p className="text-sm text-zinc-500">
          {dueText(data.due.length)}
          {data.later.length > 0 && ` · ${data.later.length} plus tard`}
          {data.fixed_total > 0 && ` · ${data.fixed_total} corrigée${data.fixed_total > 1 ? "s" : ""}`}
          {" · "}
          <Link href={`/erreurs?cours=${courseId}`} className="text-indigo-600 hover:underline">
            carnet d&apos;erreurs
          </Link>
        </p>
      </div>
      {data.due.length > 0 && (
        <button type="button" className="btn btn-rust" onClick={() => setSession(data.due)}>
          Réviser mes erreurs ({data.due.length})
        </button>
      )}
    </section>
  );
}
