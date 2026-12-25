"use client";

import { useState } from "react";
import { isChapters } from "@/lib/courseFormat";
import { api, type Course, type FramingTurn } from "@/lib/api";
import { buttonClass } from "./blocks/Feedback";
import { ErrorBox } from "./ErrorBox";
import { FramingChat } from "./FramingChat";

/**
 * Réorienter un cours qui ne plaît pas (CAD-03) : discussion avec l'IA, qui voit le plan actuel,
 * puis nouvelles attentes (modifiables) et nouveau plan ; l'IA garde les parties qui servent encore.
 * Seulement avant de publier.
 */
export function ReorientPanel({ course, onChange }: { course: Course; onChange: (c: Course) => void }) {
  const [open, setOpen] = useState(false);
  const [brief, setBrief] = useState<string | null>(null);
  const [generateAll, setGenerateAll] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Un cours en chapitres n'a rien d'écrit à l'avance.
  const chapters = isChapters(course.format);

  if (!open) {
    return (
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="w-fit text-left text-sm text-indigo-600 hover:underline"
      >
        💬 Le cours ne te plaît pas ? Réoriente-le avec l&apos;IA
      </button>
    );
  }

  const ready = (turn: FramingTurn) => {
    setBrief(turn.brief ?? "");
  };

  const apply = async () => {
    if (!brief?.trim()) return;
    const done = course.lessons_completed;
    const lost =
      done > 0
        ? ` Ta progression sur les parties que l'IA ne garde pas (${done} étape${done > 1 ? "s" : ""}) et celle des personnes avec qui tu l'as partagé seront perdues.`
        : "";
    if (!window.confirm(`Refaire le plan et les leçons de « ${course.title} » dans cette direction ?${lost}`))
      return;
    setBusy(true);
    setError(null);
    try {
      onChange(
        await api.reorientCourse(course.id, {
          brief,
          generate_all: generateAll,
        }),
      );
      setOpen(false);
      setBrief(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="grid gap-3">
      <FramingChat
        topic={course.topic}
        courseId={course.id}
        disabled={busy}
        onReady={ready}
        onClose={() => {
          setOpen(false);
          setBrief(null);
        }}
      />
      {brief !== null && (
        <div className="grid gap-3 text-sm">
          <label className="grid gap-1">
            <span className="text-zinc-600 dark:text-zinc-400">
              Nouvelle direction du cours (remplace l&apos;ancienne, modifiable) :
            </span>
            <textarea
              aria-label="Nouvelles attentes"
              value={brief}
              maxLength={3000}
              rows={Math.min(10, brief.split("\n").length + 1)}
              disabled={busy}
              onChange={(e) => setBrief(e.target.value)}
              className="input"
            />
          </label>
          {!chapters && (
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={generateAll}
                disabled={busy}
                onChange={(e) => setGenerateAll(e.target.checked)}
              />
              Générer tout le nouveau cours tout de suite
            </label>
          )}
          <p className="text-zinc-500">
            Le plan et les leçons sont refaits dans cette direction. L&apos;IA garde les parties qui la
            servent encore (avec ta progression) et les replace dans le niveau qui leur correspond. Si le
            nouveau plan échoue, l&apos;ancien cours reste en place.
            {!chapters &&
              " Le nouveau parcours part des bases et va jusqu'au niveau expert ; dis à l'IA si tu veux plusieurs chemins."}
          </p>
          {error && <ErrorBox message={error} />}
          <button
            type="button"
            className={`${buttonClass} w-fit`}
            disabled={busy || !brief.trim()}
            onClick={() => void apply()}
          >
            {busy ? "Lancement…" : "Refaire le cours dans cette direction"}
          </button>
        </div>
      )}
    </div>
  );
}
