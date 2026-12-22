"use client";

import { useCallback, useRef, useState, type KeyboardEvent } from "react";
import { TYPING_DELAY, useAutoSave } from "@/lib/autosave";
import { api, type LearnerSettings, type TimezoneMatch } from "@/lib/api";
import {
  cityLabel,
  GOAL_PRESETS,
  localTime,
  MAX_DAILY_GOAL,
  parseGoal,
  utcOffset,
  zoneHint,
} from "@/lib/timezones";
import { notifyLearning } from "@/lib/learning";
import { useResource } from "@/lib/useResource";
import { SaveStatusLine } from "./SaveStatusLine";

/** Réglages d'apprentissage : objectif du jour (XP) et fuseau horaire (jour de la série). */
export function LearnerSettingsSection() {
  const { data, error } = useResource(useCallback(() => api.getLearnerSettings(), []));
  return (
    <section className="sheet">
      <h2 className="sheet-title">Objectif du jour et série</h2>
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
  const [goalText, setGoalText] = useState(String(initial.daily_goal));
  const [timezone, setTimezone] = useState(initial.timezone);
  const [chosen, setChosen] = useState<TimezoneMatch | null>(null);
  const detected = browserTimezone();
  const goal = parseGoal(goalText);
  // Dernier objectif valide : un changement de fuseau part avec lui si le champ est invalide.
  const [lastGoal, setLastGoal] = useState(initial.daily_goal);
  const saver = useAutoSave(async (value: { daily_goal: number; timezone: string }) => {
    await api.saveLearnerSettings(value);
    notifyLearning();
    return true;
  });

  /** Enregistre l'objectif et le fuseau ; un objectif invalide annule l'envoi en attente. */
  const save = (nextGoal: number | null, zone: string, delay = 0) => {
    if (nextGoal === null) saver.cancel();
    else saver.schedule({ daily_goal: nextGoal, timezone: zone }, delay);
  };

  const pickZone = (zone: string, match: TimezoneMatch | null) => {
    setTimezone(zone);
    setChosen(match);
    save(goal ?? lastGoal, zone);
  };

  const setGoal = (text: string, delay: number) => {
    setGoalText(text);
    const parsed = parseGoal(text);
    if (parsed !== null) setLastGoal(parsed);
    save(parseGoal(text), timezone, delay);
  };

  return (
    <div className="card grid gap-3">
      <SaveStatusLine status={saver.status} />
      <div className="grid gap-1 text-sm">
        <label htmlFor="daily-goal" className="font-semibold">
          Objectif du jour (XP)
        </label>
        <div className="flex flex-wrap items-center gap-2">
          <input
            id="daily-goal"
            className="input w-28"
            type="number"
            inputMode="numeric"
            min={1}
            max={MAX_DAILY_GOAL}
            step={1}
            value={goalText}
            onChange={(e) => setGoal(e.target.value, TYPING_DELAY)}
            aria-invalid={goal === null}
          />
          {GOAL_PRESETS.map((n) => (
            <button
              key={n}
              type="button"
              className="chip"
              aria-pressed={goal === n}
              onClick={() => setGoal(String(n), 0)}
            >
              {n}
            </button>
          ))}
        </div>
        {goal === null ? (
          <span className="text-red-600">Un nombre entier de 1 à {MAX_DAILY_GOAL.toLocaleString("fr")}.</span>
        ) : (
          <span className="text-zinc-500">
            Choisis la valeur que tu veux. Une leçon rapporte environ 20 à 50 XP ; une erreur revue, 2 à 12.
          </span>
        )}
      </div>
      <div className="grid gap-1 text-sm">
        <span className="font-semibold">Fuseau horaire</span>
        <p>
          {chosen ? cityLabel(chosen) : timezone}
          <span className="text-zinc-500">
            {" "}
            · {chosen ? zoneHint(chosen) : utcOffset(timezone)} · il est {localTime(timezone)}
          </span>
        </p>
        <CitySearch onPick={(m) => pickZone(m.timezone, m)} />
        <span className="text-zinc-500">
          Tape ta ville, même petite : on prend le fuseau de la grande ville la plus proche à la même heure.
          Le jour de ta série et de ton objectif change à minuit dans ce fuseau.
          {detected && detected !== timezone && (
            <>
              {" "}
              <button
                type="button"
                className="font-semibold text-indigo-600"
                onClick={() => pickZone(detected, null)}
              >
                Utiliser celui de cet appareil ({detected})
              </button>
            </>
          )}
        </span>
      </div>
    </div>
  );
}

/** Recherche de ville au fil de la frappe (liste de suggestions, flèches + Entrée). */
function CitySearch({ onPick }: { onPick: (match: TimezoneMatch) => void }) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<TimezoneMatch[]>([]);
  const [active, setActive] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [searched, setSearched] = useState(""); // dernière recherche terminée
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const latest = useRef("");

  const change = (text: string) => {
    setQuery(text);
    latest.current = text;
    if (timer.current) clearTimeout(timer.current);
    if (text.trim().length < 2) {
      setResults([]);
      return;
    }
    timer.current = setTimeout(() => {
      api.searchTimezones(text).then(
        (found) => {
          if (latest.current !== text) return; // réponse d'une frappe précédente
          setResults(found);
          setSearched(text);
          setActive(0);
          setError(null);
        },
        (err: unknown) => setError(err instanceof Error ? err.message : String(err)),
      );
    }, 200);
  };

  const pick = (match: TimezoneMatch) => {
    onPick(match);
    latest.current = "";
    setQuery("");
    setResults([]);
  };

  const keyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (results.length === 0) return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      const step = e.key === "ArrowDown" ? 1 : -1;
      setActive((i) => (i + step + results.length) % results.length);
    } else if (e.key === "Enter") {
      e.preventDefault(); // ne pas envoyer le formulaire : choisir la ville
      pick(results[active]);
    } else if (e.key === "Escape") {
      setResults([]);
    }
  };

  return (
    <div className="relative">
      <input
        className="input w-full"
        role="combobox"
        aria-expanded={results.length > 0}
        aria-controls="city-results"
        aria-autocomplete="list"
        aria-label="Chercher une ville"
        placeholder="Chercher une ville (ex. Chicoutimi, Lyon, Tokyo…)"
        value={query}
        onChange={(e) => change(e.target.value)}
        onKeyDown={keyDown}
      />
      {error && <p className="text-red-600">{error}</p>}
      {results.length > 0 && (
        <ul id="city-results" role="listbox" className="card absolute z-10 mt-1 grid w-full gap-0 p-1">
          {results.map((m, i) => (
            <li key={`${m.city}-${m.country}-${m.timezone}`} role="option" aria-selected={i === active}>
              <button
                type="button"
                className={`w-full rounded px-2 py-1 text-left ${i === active ? "bg-indigo-50 dark:bg-indigo-950" : ""}`}
                onMouseEnter={() => setActive(i)}
                onClick={() => pick(m)}
              >
                <span className="font-semibold">{cityLabel(m)}</span>
                <span className="text-zinc-500"> · {zoneHint(m)}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {searched === query && query.trim().length >= 2 && results.length === 0 && !error && (
        <p className="text-zinc-500">Aucune ville trouvée.</p>
      )}
    </div>
  );
}
