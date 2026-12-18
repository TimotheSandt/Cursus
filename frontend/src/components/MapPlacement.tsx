"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { api, type Course, type Domain, DOMAIN_LABELS } from "@/lib/api";

/** Place du cours sur la carte du savoir ; l'auteur peut la corriger. */
export function MapPlacement({ course, onChange }: { course: Course; onChange: (c: Course) => void }) {
  const [editing, setEditing] = useState(false);
  const [domain, setDomain] = useState<Domain>(course.domain ?? "autre");
  const [discipline, setDiscipline] = useState(course.discipline ?? "");
  const [error, setError] = useState<string | null>(null);
  const owner = course.role === "owner";

  const submit = (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    api.classifyCourse(course.id, domain, discipline).then(
      (saved) => {
        onChange({ ...course, ...saved });
        setEditing(false);
      },
      (err: unknown) => setError(err instanceof Error ? err.message : String(err)),
    );
  };

  return (
    <div className="card grid gap-2">
      <h2 className="font-sans text-base font-bold">Sur la carte du savoir</h2>
      {!editing ? (
        <p className="text-sm">
          <Link href="/carte" className="text-indigo-600">
            {course.domain ? DOMAIN_LABELS[course.domain] : "Non classé"}
            {course.discipline && ` › ${course.discipline}`}
          </Link>
          {owner && (
            <button type="button" className="ml-2 text-zinc-500 underline" onClick={() => setEditing(true)}>
              modifier
            </button>
          )}
        </p>
      ) : (
        <form onSubmit={submit} className="grid gap-2 text-sm">
          <select
            className="input"
            aria-label="Domaine"
            value={domain}
            onChange={(e) => setDomain(e.target.value as Domain)}
          >
            {Object.entries(DOMAIN_LABELS).map(([key, label]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </select>
          <input
            className="input"
            aria-label="Discipline"
            placeholder="Discipline (Physique, Python…)"
            value={discipline}
            onChange={(e) => setDiscipline(e.target.value)}
          />
          <span className="flex gap-2">
            <button type="submit" className="btn btn-sm" disabled={!discipline.trim()}>
              Enregistrer
            </button>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setEditing(false)}>
              Annuler
            </button>
          </span>
          {error && <span className="text-red-600">{error}</span>}
        </form>
      )}
    </div>
  );
}
