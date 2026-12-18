"use client";

import { useCallback, useState, type FormEvent } from "react";
import { api, type LearnerSettings } from "@/lib/api";
import { notifyLearning } from "@/lib/learning";
import { useResource } from "@/lib/useResource";

/** Réglages d'apprentissage : objectif du jour (XP) et fuseau horaire (jour de la série). */
export function LearnerSettingsSection() {
  const { data, error } = useResource(useCallback(() => api.getLearnerSettings(), []));
  return (
    <section className="grid gap-3">
      <h2 className="text-xl font-semibold">Objectif du jour et série</h2>
      {error && <p className="text-sm text-red-600">{error}</p>}
      {data && <Form key={JSON.stringify(data)} initial={data} />}
    </section>
  );
}

function browserTimezone(): string | null {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || null;
  } catch {
    return null;
  }
}

function Form({ initial }: { initial: LearnerSettings }) {
  const [goal, setGoal] = useState(initial.daily_goal);
  const [timezone, setTimezone] = useState(initial.timezone);
  const [message, setMessage] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const detected = browserTimezone();

  const submit = (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setMessage(null);
    api.saveLearnerSettings({ daily_goal: goal, timezone: timezone.trim() }).then(
      () => {
        setSaving(false);
        setMessage("Enregistré ✓");
        notifyLearning();
      },
      (err: unknown) => {
        setSaving(false);
        setMessage(err instanceof Error ? err.message : String(err));
      },
    );
  };

  return (
    <form onSubmit={submit} className="card grid gap-3">
      <label className="grid gap-1 text-sm">
        <span className="font-semibold">Objectif du jour : {goal} XP</span>
        <input
          type="range"
          min={10}
          max={200}
          step={10}
          value={goal}
          onChange={(e) => setGoal(Number(e.target.value))}
        />
        <span className="text-zinc-500">
          Une leçon rapporte environ 20 à 50 XP ; une erreur revue, 2 à 12.
        </span>
      </label>
      <label className="grid gap-1 text-sm">
        <span className="font-semibold">Fuseau horaire</span>
        <input className="input" value={timezone} onChange={(e) => setTimezone(e.target.value)} />
        <span className="text-zinc-500">
          Le jour de ta série et de ton objectif change à minuit dans ce fuseau.
          {detected && detected !== timezone && (
            <>
              {" "}
              <button
                type="button"
                className="font-semibold text-indigo-600"
                onClick={() => setTimezone(detected)}
              >
                Utiliser celui de cet appareil ({detected})
              </button>
            </>
          )}
        </span>
      </label>
      <div className="flex items-center gap-3">
        <button type="submit" className="btn btn-sm" disabled={saving}>
          {saving ? "Enregistrement…" : "Enregistrer"}
        </button>
        {message && <span className="text-sm">{message}</span>}
      </div>
    </form>
  );
}
