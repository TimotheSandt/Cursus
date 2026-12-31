"use client";

import { useState } from "react";
import { difficultyChoices, THEME_INFO } from "@/lib/culture";
import {
  COUNT_CHOICES,
  MAX_QUESTIONS,
  MIN_QUESTIONS,
  parseCount,
  REVEAL_CHOICES,
  type RoomSettings,
  SECONDS_CHOICES,
} from "@/lib/rooms";

/**
 * Questions et temps d'un salon. Chaque choix part tout de suite (`onChange`) ; un sujet précis
 * part quand on le valide.
 */
export function RoomSettingsForm({
  value,
  onChange,
}: {
  value: RoomSettings;
  onChange: (settings: RoomSettings) => void;
}) {
  const [asking, setAsking] = useState(value.kind === "subject");
  const [subject, setSubject] = useState(value.subject);
  const pick = (patch: Partial<RoomSettings>) => {
    setAsking(false);
    onChange({ ...value, theme: null, subject: "", ...patch });
  };
  const ready = subject.trim().length >= 2 && !(value.kind === "subject" && value.subject === subject.trim());

  return (
    <div className="grid gap-4">
      <div className="grid gap-2" role="group" aria-label="Questions">
        <p className="eyebrow">Questions</p>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            className="chip"
            aria-pressed={!asking && value.kind === "mix"}
            onClick={() => pick({ kind: "mix" })}
          >
            🎲 Mélange
          </button>
          {Object.entries(THEME_INFO).map(([code, t]) => (
            <button
              key={code}
              type="button"
              className="chip"
              aria-pressed={!asking && value.kind === "theme" && value.theme === code}
              onClick={() => pick({ kind: "theme", theme: code })}
            >
              {t.icon} {t.label}
            </button>
          ))}
          <button type="button" className="chip" aria-pressed={asking} onClick={() => setAsking(true)}>
            ✏️ Un sujet précis
          </button>
        </div>
        {asking && (
          <form
            className="flex flex-wrap gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              onChange({ ...value, kind: "subject", theme: null, subject: subject.trim() });
            }}
          >
            <input
              className="input min-w-0 flex-1"
              value={subject}
              maxLength={120}
              onChange={(e) => setSubject(e.target.value)}
              placeholder="Les volcans, la Rome antique, les échecs…"
              aria-label="Sujet du quiz"
            />
            <button type="submit" className="btn btn-ghost" disabled={!ready}>
              {ready || subject.trim().length < 2 ? "Choisir" : "Choisi ✓"}
            </button>
          </form>
        )}
      </div>
      <div className="grid gap-2" role="group" aria-label="Difficulté">
        <p className="eyebrow">Difficulté</p>
        <div className="flex flex-wrap gap-2">
          {difficultyChoices("room").map((d) => (
            <button
              key={d.value}
              type="button"
              className="chip"
              title={d.hint}
              aria-pressed={value.difficulty === d.value}
              onClick={() => onChange({ ...value, difficulty: d.value as RoomSettings["difficulty"] })}
            >
              {d.icon} {d.label}
            </button>
          ))}
        </div>
      </div>
      <div className="grid gap-2" role="group" aria-label="Nombre de questions">
        <p className="eyebrow">Nombre de questions</p>
        <div className="flex flex-wrap items-center gap-2">
          {COUNT_CHOICES.map((n) => (
            <button
              key={n}
              type="button"
              className="chip"
              aria-pressed={value.question_count === n}
              onClick={() => onChange({ ...value, question_count: n })}
            >
              {n}
            </button>
          ))}
          <OtherCount
            key={value.question_count}
            value={value.question_count}
            onChange={(n) => onChange({ ...value, question_count: n })}
          />
        </div>
      </div>
      <div className="grid gap-2" role="group" aria-label="Temps par question">
        <p className="eyebrow">Temps par question</p>
        <div className="flex flex-wrap gap-2">
          {SECONDS_CHOICES.map((s) => (
            <button
              key={s.value}
              type="button"
              className="chip"
              aria-pressed={value.seconds === s.value}
              onClick={() => onChange({ ...value, seconds: s.value })}
            >
              {s.label}
            </button>
          ))}
        </div>
      </div>
      <div className="grid gap-2" role="group" aria-label="Après la bonne réponse">
        <p className="eyebrow">Après la bonne réponse, question suivante</p>
        <div className="flex flex-wrap gap-2">
          {REVEAL_CHOICES.map((r) => (
            <button
              key={r.value}
              type="button"
              className="chip"
              aria-pressed={value.reveal_seconds === r.value}
              onClick={() => onChange({ ...value, reveal_seconds: r.value })}
            >
              {r.label}
            </button>
          ))}
        </div>
      </div>
      <div className="grid gap-2" role="group" aria-label="Qui écrit les questions">
        <p className="eyebrow">Qui écrit les questions qui manquent</p>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            className="chip"
            aria-pressed={!value.shared_ai}
            onClick={() => onChange({ ...value, shared_ai: false })}
          >
            👑 L&apos;IA de l&apos;hôte
          </button>
          <button
            type="button"
            className="chip"
            aria-pressed={value.shared_ai}
            onClick={() => onChange({ ...value, shared_ai: true })}
          >
            🤝 Nos IA, chacun son tour
          </button>
        </div>
      </div>
    </div>
  );
}

/** Un autre nombre de questions, pris en compte avec Entrée ou en quittant le champ. */
function OtherCount({ value, onChange }: { value: number; onChange: (n: number) => void }) {
  const chosen = COUNT_CHOICES.includes(value) ? "" : String(value);
  const [text, setText] = useState(chosen);
  const wrong = text !== "" && parseCount(text) === null;
  const send = () => {
    const n = parseCount(text);
    if (n !== null && n !== value) onChange(n);
  };
  return (
    <label className="flex items-center gap-2 text-sm">
      Autre :
      <input
        type="number"
        className="input w-24"
        min={MIN_QUESTIONS}
        max={MAX_QUESTIONS}
        value={text}
        placeholder={`${MIN_QUESTIONS} à ${MAX_QUESTIONS}`}
        aria-invalid={wrong}
        onChange={(e) => setText(e.target.value)}
        onBlur={send}
        onKeyDown={(e) => {
          if (e.key === "Enter") send();
        }}
      />
      {wrong && (
        <span className="text-red-600" role="alert">
          De {MIN_QUESTIONS} à {MAX_QUESTIONS}
        </span>
      )}
    </label>
  );
}
