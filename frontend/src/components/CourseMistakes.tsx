"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { api, type Mistake } from "@/lib/api";
import { dueText } from "@/lib/revisions";
import { useResource } from "@/lib/useResource";
import { MistakeCard, ReviewSession } from "./MistakeReview";

/** Erreurs faites dans ce cours (carnet d'erreurs), listées sur sa page : celles du jour se
 * revoient ici même. Rien n'est affiché tant que le cours n'a pas d'erreur. */
export function CourseMistakes({ courseId }: { courseId: number }) {
  const { data, reload } = useResource(useCallback(() => api.getMistakes(courseId), [courseId]));
  const [session, setSession] = useState<Mistake[] | null>(null);
  const shown = Boolean(data);
  useEffect(() => {
    // Arrivée depuis « Voir les erreurs » (Révisions) : la liste se charge après la page.
    if (shown && window.location.hash === "#erreurs")
      document.getElementById("erreurs")?.scrollIntoView({ block: "start" });
  }, [shown]);
  if (!data || data.due.length + data.later.length + data.fixed_total === 0) return null;
  const today = new Date().toLocaleDateString("sv-SE");

  return (
    <section id="erreurs" className="grid scroll-mt-24 gap-3" aria-labelledby="erreurs-titre">
      <div className="flex flex-wrap items-center gap-3">
        <h2 id="erreurs-titre" className="flex-1 text-xl font-bold">
          🔁 Mes erreurs dans ce cours
        </h2>
        {!session && data.due.length > 0 && (
          <button type="button" className="btn btn-rust btn-sm" onClick={() => setSession(data.due)}>
            Revoir les {data.due.length}
          </button>
        )}
      </div>
      {session ? (
        <ReviewSession
          mistakes={session}
          onDone={() => {
            setSession(null);
            reload();
          }}
        />
      ) : (
        <>
          <p className="text-sm text-zinc-500">
            {dueText(data.due.length)}
            {data.later.length > 0 && ` · ${data.later.length} plus tard`}
            {data.fixed_total > 0 && ` · ${data.fixed_total} corrigée${data.fixed_total > 1 ? "s" : ""}`}
            {" · "}
            <Link href={`/erreurs?cours=${courseId}`} className="text-indigo-600 hover:underline">
              carnet d&apos;erreurs
            </Link>
          </p>
          {[...data.due, ...data.later].map((m) => (
            <MistakeCard key={m.id} mistake={m} today={today} inCourse />
          ))}
        </>
      )}
    </section>
  );
}
