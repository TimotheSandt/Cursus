"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import { api, type Course } from "@/lib/api";
import { canWrite } from "@/lib/coauthors";
import { partHeading } from "@/lib/courseFormat";
import { isFurther } from "@/lib/levels";
import { useResource } from "@/lib/useResource";
import { ErrorBox } from "./ErrorBox";

/**
 * Un cours (EXA-07) : pas de parcours ni de leçons écrites à l'avance. Ses grands chapitres et
 * leurs petits chapitres servent à choisir ce qu'on révise avec l'assistant ; le point de départ
 * se fait une fois pour tout le cours.
 */
export function CourseChapters({ course, onChange }: { course: Course; onChange: (c: Course) => void }) {
  const { data: sessions } = useResource(useCallback(() => api.listCoach(course.id), [course.id]));
  const [error, setError] = useState<string | null>(null);
  const reviser = `/courses/${course.id}/reviser`;
  const pointDone = sessions?.some((s) => s.kind === "point" && s.status === "done") ?? false;
  const canRevise = course.role !== "visitor";

  const prepare = async (levelId: number) => {
    setError(null);
    try {
      onChange(await api.generateLevel(course.id, levelId));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  return (
    <div className="grid gap-4">
      {canRevise && sessions && (
        <div
          className={`card flex flex-wrap items-center gap-3 ${
            pointDone ? "" : "border-amber-300 bg-amber-50 dark:border-amber-800 dark:bg-amber-950/40"
          }`}
        >
          <div className="grid flex-1 gap-0.5">
            <p className="font-semibold">
              {pointDone ? "🧭 Point de départ fait" : "🧭 Commence par faire le point"}
            </p>
            <p className="text-sm text-zinc-600 dark:text-zinc-400">
              {pointDone
                ? "Chaque séance part de ton bilan. Tu peux le refaire quand tu veux."
                : "Un petit échange et un court test sur tout le cours, une seule fois : chaque séance part de ce bilan."}
            </p>
          </div>
          <Link
            href={`/courses/${course.id}/point`}
            className={pointDone ? "btn btn-ghost btn-sm" : "btn btn-sm"}
          >
            {pointDone ? "Revoir le point" : "Faire le point"}
          </Link>
        </div>
      )}
      {error && <ErrorBox message={error} />}
      <ol className="grid gap-3" aria-label="Chapitres du cours">
        {course.levels.map((level, i) => {
          const heading = partHeading(course.levels, i);
          const small = level.modules.filter((m) => m.kind === "module");
          const href = `${reviser}?niveau=${level.id}`;
          return (
            <li key={level.id} className="grid gap-2">
              {heading && <p className="eyebrow mt-2">{heading}</p>}
              <section className="card grid gap-3" aria-labelledby={`chapitre-${level.id}`}>
                <div className="flex flex-wrap items-start gap-3">
                  <div className="grid flex-1 gap-1">
                    <h3 id={`chapitre-${level.id}`} className="text-lg font-bold">
                      {level.status === "ready" && canRevise ? (
                        <Link href={href} className="hover:underline">
                          {level.title}
                        </Link>
                      ) : (
                        level.title
                      )}
                    </h3>
                    {level.description && <p className="text-sm text-zinc-500">{level.description}</p>}
                  </div>
                  {level.status === "ready" && canRevise && (
                    <Link href={href} className="btn btn-rust btn-sm">
                      🎓 Réviser
                    </Link>
                  )}
                  {level.status === "todo" && course.claude_app && (
                    <span className="text-sm text-zinc-500">à préparer par ton app</span>
                  )}
                  {level.status === "planning" && (
                    <span className="text-sm text-zinc-500" role="status">
                      ✨ l&apos;IA prépare ce chapitre…
                    </span>
                  )}
                  {(level.status === "todo" || level.status === "failed") &&
                    canWrite(course.role) &&
                    !course.claude_app && (
                      <button
                        type="button"
                        className="btn btn-ghost btn-sm"
                        onClick={() => void prepare(level.id)}
                      >
                        {level.status === "failed"
                          ? "⚠️ Relancer la préparation"
                          : isFurther(level)
                            ? "Préparer (facultatif)"
                            : "Préparer"}
                      </button>
                    )}
                </div>
                {small.length > 0 && (
                  <ul className="grid gap-1.5 border-l-2 border-zinc-200 pl-3 dark:border-zinc-800">
                    {small.map((m) => (
                      <li key={m.id} className="flex flex-wrap items-center gap-2 text-sm">
                        <span className="flex-1">
                          {canRevise ? (
                            <Link href={`${href}&partie=${m.id}`} className="font-semibold hover:underline">
                              {m.title}
                            </Link>
                          ) : (
                            <span className="font-semibold">{m.title}</span>
                          )}
                          {m.detail && <span className="tag ml-2">Détail</span>}
                          <span className="ml-2 text-zinc-500">
                            {m.lessons.length} point{m.lessons.length > 1 ? "s" : ""}
                          </span>
                        </span>
                        {canRevise && (
                          <Link href={`${href}&partie=${m.id}`} className="text-indigo-600 hover:underline">
                            Réviser
                          </Link>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
