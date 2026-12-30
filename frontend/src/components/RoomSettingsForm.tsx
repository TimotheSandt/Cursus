"use client";

import { useState } from "react";
import { THEME_INFO } from "@/lib/culture";
import { REVEAL_CHOICES, type RoomSettings, SECONDS_CHOICES } from "@/lib/rooms";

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
