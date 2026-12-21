"use client";

import { useCallback, useState } from "react";
import { api, type Course } from "@/lib/api";
import { useResource } from "@/lib/useResource";
import { ErrorBox } from "./ErrorBox";

const DOCS_SHOWN = 3;
const OPEN_KEY = "cursus.courseDocuments.open";

function savedOpen(): boolean | null {
  if (typeof window === "undefined") return null;
  const v = window.localStorage.getItem(OPEN_KEY);
  return v === null ? null : v === "1";
}

function rememberOpen(open: boolean) {
  window.localStorage.setItem(OPEN_KEY, open ? "1" : "0");
}

/** Documents d'un cours (son auteur) : en importer un, en ajouter parmi les siens ou en retirer.
 * C'est la seule façon de compléter un cours : l'IA range chaque document ajouté (nouveau grand
 * chapitre, petit chapitre ajouté à un chapitre, titres retouchés) et l'assistant s'en sert pour
 * réviser ; repartager le cours envoie ces changements à ceux qui l'ont reçu. */
export function CourseDocuments({ course, onChange }: { course: Course; onChange: (c: Course) => void }) {
  const { data: mine } = useResource(useCallback(() => api.listDocuments(), []));
  const [choice, setChoice] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Liste repliable pour prendre moins de place : le dernier choix est gardé (tous cours confondus) ;
  // sans choix, elle est ouverte s'il y a peu de documents.
  const [open, setOpen] = useState(() => savedOpen() ?? course.documents.length <= DOCS_SHOWN);
  const ids = course.documents.map((d) => d.id);
  const others = (mine ?? []).filter((d) => !ids.includes(d.id));

  const save = async (next: number[] | File) => {
    setBusy(true);
    setError(null);
    try {
      const wanted = next instanceof File ? [...ids, (await api.uploadDocument(next)).id] : next;
      onChange(await api.setCourseDocuments(course.id, wanted));
      setChoice("");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="card grid gap-3 text-sm" aria-labelledby="documents-du-cours">
      <details
        className="group"
        open={open}
        onToggle={(e) => {
          const now = e.currentTarget.open;
          setOpen(now);
          rememberOpen(now);
        }}
      >
        <summary className="flex cursor-pointer list-none items-baseline justify-between gap-2 [&::-webkit-details-marker]:hidden">
          <h2 id="documents-du-cours" className="font-sans text-base font-bold">
            📚 Documents du cours ({course.documents.length})
          </h2>
          <span className="shrink-0 text-xs font-semibold text-indigo-600 dark:text-indigo-300">
            {open ? "Masquer ▴" : "Afficher ▾"}
          </span>
        </summary>
        <p className="mt-3 text-zinc-500">
          Pour compléter le cours, ajoute un document : l&apos;IA voit s&apos;il faut un nouveau chapitre,
          compléter un chapitre ou réorganiser les chapitres (déplacer, fusionner). L&apos;assistant s&apos;en
          sert aussi en révisant.
        </p>
        {course.documents.length > 0 && (
          <ul className="mt-3 grid gap-1">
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
      </details>
      <div className="flex flex-col gap-2">
        {mine && (
          <form
            className="flex min-w-0 flex-1 flex-wrap gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              if (choice) save([...ids, Number(choice)]);
            }}
          >
            <select
              aria-label="Document à ajouter"
              className="input min-w-0 flex-1"
              value={choice}
              disabled={busy || others.length === 0}
              onChange={(e) => setChoice(e.target.value)}
            >
              <option value="">
                {others.length
                  ? `Mes documents déjà importés (${others.length})…`
                  : "Aucun autre document importé"}
              </option>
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
        )}
        <label className={`btn btn-sm w-fit ${busy ? "pointer-events-none opacity-60" : "cursor-pointer"}`}>
          {busy ? "L'IA range le document…" : "Importer un document"}
          <input
            type="file"
            className="sr-only"
            disabled={busy}
            accept=".pdf,.md,.txt,.docx,.html,.htm"
            onChange={(e) => {
              const file = e.target.files?.[0];
              e.target.value = "";
              if (file) save(file);
            }}
          />
        </label>
      </div>
      {error && <ErrorBox message={error} />}
    </section>
  );
}
