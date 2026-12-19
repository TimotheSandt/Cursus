"use client";

import { useState } from "react";
import { api, type Course } from "@/lib/api";
import { ErrorBox } from "./ErrorBox";

type Props = { course: Course; onChange: (course: Course) => void };

/** Complète un cours en chapitres : l'IA écrit le titre, les notions et le plan du chapitre. */
export function AddChapterForm({ course, onChange }: Props) {
  const [subject, setSubject] = useState("");
  const [further, setFurther] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSending(true);
    setError(null);
    try {
      onChange(await api.addChapter(course.id, subject.trim(), further));
      setSubject("");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSending(false);
    }
  };

  const busy = sending || course.generating;
  return (
    <form onSubmit={submit} className="card grid gap-2">
      <h2 className="font-sans text-base font-bold">Ajouter un chapitre</h2>
      <p className="text-sm text-zinc-500">
        Dis ce que tu veux voir ensuite : l&apos;IA prépare un nouveau chapitre à la suite des autres.
      </p>
      <input
        aria-label="Sujet du nouveau chapitre"
        placeholder="Ex. : les couleurs sur un écran"
        value={subject}
        maxLength={300}
        disabled={busy}
        onChange={(e) => setSubject(e.target.value)}
        className="input"
      />
      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={further}
          disabled={busy}
          onChange={(e) => setFurther(e.target.checked)}
          className="accent-indigo-600"
        />
        Pour aller plus loin : un sujet qui sort du cours (facultatif, ne compte pas pour le finir)
      </label>
      <button
        type="submit"
        className="btn btn-ghost btn-sm w-fit"
        disabled={busy || subject.trim().length < 2}
      >
        {course.generating ? "✨ Préparation en cours…" : "Ajouter"}
      </button>
      {error && <ErrorBox message={error} />}
    </form>
  );
}
