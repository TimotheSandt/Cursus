"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import { api, type Course } from "@/lib/api";
import { useResource } from "@/lib/useResource";
import { ErrorBox } from "./ErrorBox";

/** Documents d'un cours (son auteur) : en ajouter parmi les siens ou en retirer. L'assistant
 * s'en sert pour réviser ; un document ajouté est rangé par l'IA (chapitre ajouté, titres
 * retouchés) ; repartager le cours envoie ces changements à ceux qui l'ont reçu. */
export function CourseDocuments({ course, onChange }: { course: Course; onChange: (c: Course) => void }) {
  const { data: mine } = useResource(useCallback(() => api.listDocuments(), []));
  const [choice, setChoice] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const ids = course.documents.map((d) => d.id);
  const others = (mine ?? []).filter((d) => !ids.includes(d.id));

  const save = async (next: number[]) => {
    setBusy(true);
    setError(null);
    try {
      onChange(await api.setCourseDocuments(course.id, next));
      setChoice("");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <details className="text-sm">
      <summary className="cursor-pointer text-zinc-500">
        📚 {course.documents.length} document{course.documents.length > 1 ? "s" : ""}
      </summary>
      <div className="mt-2 grid gap-2">
        {course.documents.length > 0 && (
          <ul className="grid gap-1">
            {course.documents.map((d) => (
              <li key={d.id} className="flex items-center gap-2">
                <span className="min-w-0 flex-1 truncate">{d.filename}</span>
                <button
                  type="button"
                  disabled={busy}
                  aria-label={`Retirer ${d.filename}`}
                  className="text-red-600 hover:underline"
                  onClick={() => save(ids.filter((id) => id !== d.id))}
                >
                  Retirer
                </button>
              </li>
            ))}
          </ul>
        )}
        {others.length > 0 ? (
          <form
            className="flex flex-wrap gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              if (choice) save([...ids, Number(choice)]);
            }}
          >
            <select
              aria-label="Document à ajouter"
              className="input min-w-0 flex-1"
              value={choice}
              onChange={(e) => setChoice(e.target.value)}
            >
              <option value="">Mes documents…</option>
              {others.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.filename}
                </option>
              ))}
            </select>
            <button type="submit" className="btn btn-ghost btn-sm" disabled={busy || !choice}>
              Ajouter
            </button>
          </form>
        ) : (
          <p className="text-zinc-500">
            Importe d&apos;abord un document dans <Link href="/documents">Mes documents</Link>.
          </p>
        )}
        <p className="text-xs text-zinc-500">
          L&apos;assistant s&apos;en sert en révisant. Un document ajouté est rangé par l&apos;IA : elle peut
          ajouter un chapitre ou retoucher un peu la structure.
        </p>
        {error && <ErrorBox message={error} />}
      </div>
    </details>
  );
}
