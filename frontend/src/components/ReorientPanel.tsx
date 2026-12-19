"use client";

import { useState } from "react";
import { api, type Course, type FramingTurn, LEVEL_LABELS, type Level, levelRange } from "@/lib/api";
import { keepableParts, lostSteps } from "@/lib/reorient";
import { buttonClass } from "./blocks/Feedback";
import { ErrorBox } from "./ErrorBox";
import { FramingChat } from "./FramingChat";

const LEVELS = Object.keys(LEVEL_LABELS) as Level[];

/**
 * Réorienter un cours qui ne plaît pas (CAD-03) : discussion avec l'IA, qui voit le plan actuel,
 * puis nouvelles attentes (modifiables), parties à garder et nouveau plan. Seulement avant de publier.
 */
export function ReorientPanel({ course, onChange }: { course: Course; onChange: (c: Course) => void }) {
  const [open, setOpen] = useState(false);
  const [brief, setBrief] = useState<string | null>(null);
  const [level, setLevel] = useState<Level>(course.level);
  const [levelEnd, setLevelEnd] = useState<Level>(course.level_end);
  const [generateAll, setGenerateAll] = useState(false);
  const [keep, setKeep] = useState<ReadonlySet<number>>(new Set());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Un cours en chapitres n'a qu'un niveau.
  const chapters = course.format === "cours";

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
    // Niveau d'arrivée jamais avant le départ (l'IA peut n'en proposer qu'un des deux).
    const start = turn.level ?? level;
    const end = turn.level_end ?? levelEnd;
    setLevel(start);
    setLevelEnd(LEVELS.indexOf(end) < LEVELS.indexOf(start) ? start : end);
  };

  const parts = keepableParts(course);
  const toggle = (id: number) =>
    setKeep((current) => {
      const next = new Set(current);
      if (!next.delete(id)) next.add(id);
      return next;
    });
  const apply = async () => {
    if (!brief?.trim()) return;
    const done = lostSteps(course, keep);
    const lost =
      done > 0
        ? ` Ta progression hors des parties gardées (${done} étape${done > 1 ? "s" : ""}) et celle des personnes avec qui tu l'as partagé seront perdues.`
        : "";
    if (!window.confirm(`Refaire le plan et les leçons de « ${course.title} » dans cette direction ?${lost}`))
      return;
    setBusy(true);
    setError(null);
    try {
      onChange(
        await api.reorientCourse(course.id, {
          brief,
          level,
          level_end: chapters ? level : levelEnd,
          generate_all: generateAll,
          keep_module_ids: [...keep],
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
          <div className="flex flex-wrap items-center gap-2">
            <label className="flex items-center gap-2">
              {chapters ? "Niveau" : "De"}
              <select
                aria-label="Niveau de départ"
                value={level}
                disabled={busy}
                onChange={(e) => {
                  const start = e.target.value as Level;
                  setLevel(start);
                  if (LEVELS.indexOf(levelEnd) < LEVELS.indexOf(start)) setLevelEnd(start);
                }}
                className="input"
              >
                {LEVELS.map((value) => (
                  <option key={value} value={value}>
                    {LEVEL_LABELS[value]}
                  </option>
                ))}
              </select>
            </label>
            <label className={chapters ? "hidden" : "flex items-center gap-2"}>
              à
              <select
                aria-label="Niveau d'arrivée"
                value={levelEnd}
                disabled={busy}
                onChange={(e) => setLevelEnd(e.target.value as Level)}
                className="input"
              >
                {LEVELS.map((value) => (
                  <option key={value} value={value} disabled={LEVELS.indexOf(value) < LEVELS.indexOf(level)}>
                    {LEVEL_LABELS[value]}
                  </option>
                ))}
              </select>
            </label>
          </div>
          {(level !== course.level || (!chapters && levelEnd !== course.level_end)) && (
            <p className="text-zinc-500">
              Avant : {levelRange(course.level, course.level_end)} · après :{" "}
              {levelRange(level, chapters ? level : levelEnd)}
            </p>
          )}
          {parts.length > 0 && (
            <fieldset className="grid gap-1">
              <legend className="mb-1 text-zinc-600 dark:text-zinc-400">
                Parties à garder telles quelles (leçons, tests et progression) ; le reste est refait :
              </legend>
              {parts.map((group) => (
                <div key={group.level} className="grid gap-1">
                  <p className="text-xs text-zinc-500">{group.level}</p>
                  {group.modules.map((m) => {
                    const doneHere = m.lessons.filter((le) => le.completed).length;
                    return (
                      <label key={m.id} className="flex items-center gap-2">
                        <input
                          type="checkbox"
                          checked={keep.has(m.id)}
                          disabled={busy}
                          onChange={() => toggle(m.id)}
                        />
                        <span>
                          {m.title}
                          {doneHere > 0 && (
                            <span className="text-zinc-500">
                              {" "}
                              · {doneHere}/{m.lessons.length} faites
                            </span>
                          )}
                        </span>
                      </label>
                    );
                  })}
                </div>
              ))}
            </fieldset>
          )}
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={generateAll}
              disabled={busy}
              onChange={(e) => setGenerateAll(e.target.checked)}
            />
            Générer tout le nouveau cours tout de suite
          </label>
          <p className="text-zinc-500">
            Le plan et les leçons sont refaits dans cette direction ; les parties gardées sont replacées dans
            le niveau qui leur correspond. Si le nouveau plan échoue, l&apos;ancien cours reste en place.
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
