import Link from "next/link";
import type { LessonSummary, Role } from "@/lib/api";
import { stepStatus } from "@/lib/steps";

/** Étapes d'un module (leçons, test, résumé express ou examen), avec leur état. */
export function StepList({ lessons, role }: { lessons: LessonSummary[]; role: Role }) {
  return (
    <ol className="grid gap-1">
      {lessons.map((l) => {
        const { icon, note } = stepStatus(l, role);
        const content = (
          <>
            <span aria-hidden className="mt-0.5">
              {icon}
            </span>
            <span>
              <span className="font-medium">{l.title}</span>
              <span className="block text-sm text-zinc-500">
                {l.summary}
                {note && <span className="italic"> · {note}</span>}
              </span>
            </span>
          </>
        );
        return (
          <li key={l.id} data-kind={l.kind}>
            {l.locked ? (
              <div className="flex items-start gap-3 rounded-lg p-2 opacity-60">{content}</div>
            ) : (
              <Link
                href={`/lessons/${l.id}`}
                className="flex items-start gap-3 rounded-lg p-2 hover:bg-zinc-50 dark:hover:bg-zinc-900"
              >
                {content}
              </Link>
            )}
          </li>
        );
      })}
    </ol>
  );
}
