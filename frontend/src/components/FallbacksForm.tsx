"use client";

import { useState } from "react";
import type { AIRoleName, AppSettings, FallbacksInput } from "@/lib/api";
import { connectionName } from "@/lib/aiRoles";
import { addEntry, fallbacksDraft, fallbacksInput, moveEntry, type FallbacksDraft } from "@/lib/fallbacks";
import { ModelPicker } from "./ModelPicker";

const input =
  "min-w-0 rounded-lg border border-zinc-300 px-3 py-1.5 text-sm dark:border-zinc-700 dark:bg-zinc-900";
const smallButton =
  "rounded-md border border-zinc-300 px-2 py-0.5 text-sm hover:bg-zinc-100 disabled:opacity-40 dark:border-zinc-700 dark:hover:bg-zinc-800";

const ROLE_BADGE: Record<AIRoleName, string> = {
  main: "🧠 principale",
  light: "🪶 économique",
  review: "🔎 revue",
};

/** Liste classée des IA de secours : essayées quand l'IA d'un rôle échoue. */
export function FallbacksForm({
  settings,
  onSave,
}: {
  settings: AppSettings;
  onSave: (input: FallbacksInput) => Promise<boolean>;
}) {
  const [draft, setDraft] = useState<FallbacksDraft>(() => fallbacksDraft(settings));
  const [busy, setBusy] = useState(false);
  const [addConnection, setAddConnection] = useState("");
  const [addModel, setAddModel] = useState("");
  const changed =
    JSON.stringify(fallbacksInput(draft)) !== JSON.stringify(fallbacksInput(fallbacksDraft(settings)));
  const connections = new Map(settings.connections.map((c) => [c.id, c]));
  const adding = addConnection ? connections.get(Number(addConnection)) : undefined;

  /** Rôles dont l'IA est sur cette ligne (connexion + modèle). */
  const rolesOn = (connectionId: number, model: string) =>
    (Object.keys(ROLE_BADGE) as AIRoleName[]).filter((name) => {
      const role = settings.roles[name];
      if (!role || role.connection_id !== connectionId) return false;
      return (role.model || connections.get(connectionId)?.model) === model;
    });

  const setEntries = (update: (entries: FallbacksDraft["entries"]) => FallbacksDraft["entries"]) =>
    setDraft((d) => ({ ...d, entries: update(d.entries) }));

  return (
    <form
      className="grid gap-3"
      onSubmit={async (event) => {
        event.preventDefault();
        setBusy(true);
        await onSave(fallbacksInput(draft));
        setBusy(false);
      }}
    >
      <p className="text-sm text-zinc-500">
        Classe tes IA de la plus forte (en haut) à la plus faible. Si l&apos;IA d&apos;un rôle ne répond pas
        (panne, quota, clé refusée), Cursus essaie les IA placées <strong>plus bas</strong>, dans
        l&apos;ordre. Tu peux mettre plusieurs modèles d&apos;une même connexion.
      </p>
      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={draft.enabled}
          onChange={(e) => setDraft((d) => ({ ...d, enabled: e.target.checked }))}
          className="accent-indigo-600"
        />
        Utiliser des IA de secours quand une IA échoue
      </label>
      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={draft.allowUp}
          disabled={!draft.enabled}
          onChange={(e) => setDraft((d) => ({ ...d, allowUp: e.target.checked }))}
          className="accent-indigo-600"
        />
        Si aucune IA plus bas ne répond, essayer aussi celles plus haut (souvent plus chères)
      </label>

      <ol className={`grid gap-1 ${draft.enabled ? "" : "opacity-50"}`} aria-label="IA de secours classées">
        {draft.entries.map((entry, index) => {
          const conn = connections.get(entry.connection_id);
          const roles = rolesOn(entry.connection_id, entry.model);
          return (
            <li
              key={`${entry.connection_id}-${entry.model}`}
              className="flex flex-wrap items-center gap-2 rounded-lg border border-zinc-200 px-3 py-1.5 text-sm dark:border-zinc-800"
            >
              <span className="w-6 text-right font-mono text-zinc-500">{index + 1}.</span>
              <span className="min-w-0 flex-1">
                {conn ? connectionName(conn, settings) : "?"} ·{" "}
                <span className="font-mono">{entry.model}</span>
                {conn && !conn.complete && <span className="text-amber-600"> (à compléter)</span>}
                {roles.map((name) => (
                  <span
                    key={name}
                    className="ml-2 rounded-full bg-indigo-50 px-2 py-0.5 text-xs text-indigo-700 dark:bg-indigo-950 dark:text-indigo-300"
                  >
                    {ROLE_BADGE[name]}
                  </span>
                ))}
              </span>
              <button
                type="button"
                aria-label={`Monter ${entry.model}`}
                disabled={index === 0}
                onClick={() => setEntries((e) => moveEntry(e, index, -1))}
                className={smallButton}
              >
                ↑
              </button>
              <button
                type="button"
                aria-label={`Descendre ${entry.model}`}
                disabled={index === draft.entries.length - 1}
                onClick={() => setEntries((e) => moveEntry(e, index, 1))}
                className={smallButton}
              >
                ↓
              </button>
              <button
                type="button"
                aria-label={`Retirer ${entry.model}`}
                onClick={() => setEntries((e) => e.filter((_, i) => i !== index))}
                className={smallButton}
              >
                ✕
              </button>
            </li>
          );
        })}
      </ol>
      {draft.entries.length === 0 && (
        <p className="text-xs text-zinc-500">
          Liste vide : à l&apos;enregistrement, on revient à la liste par défaut (le modèle de base de chaque
          connexion). Pour n&apos;avoir aucun secours, décoche la première case.
        </p>
      )}

      <div className="flex flex-wrap items-end gap-2">
        <label className="grid gap-1 text-sm" htmlFor="secours-connexion">
          Ajouter en bas
          <select
            id="secours-connexion"
            value={addConnection}
            onChange={(e) => {
              setAddConnection(e.target.value);
              setAddModel("");
            }}
            className={input}
          >
            <option value="">choisir une connexion…</option>
            {settings.connections.map((c) => (
              <option key={c.id} value={c.id}>
                {connectionName(c, settings)}
              </option>
            ))}
          </select>
        </label>
        {adding && (
          <>
            <label className="grid gap-1 text-sm" htmlFor="secours-modele">
              Modèle (vide : celui de la connexion)
              <ModelPicker
                key={adding.id}
                id="secours-modele"
                known={settings.kinds.find((k) => k.name === adding.kind)?.models ?? []}
                connectionId={adding.id}
                placeholder={adding.model}
                value={addModel}
                onChange={setAddModel}
                className={`${input} font-mono`}
              />
            </label>
            <button
              type="button"
              onClick={() => {
                setEntries((e) =>
                  addEntry(e, { connection_id: adding.id, model: addModel.trim() || adding.model }),
                );
                setAddModel("");
              }}
              className={smallButton}
            >
              Ajouter
            </button>
          </>
        )}
      </div>
      <p className="text-xs text-zinc-500">
        Exemple : Opus, Sonnet, Gemini Argon, Gemini 3, GPT OSS. Si la revue est sur Argon et qu&apos;Argon ne
        répond pas, Cursus essaie Gemini 3, puis GPT OSS ; si aucune ne répond et que tu l&apos;autorises,
        Sonnet, puis Opus. Une leçon écrite par une IA de secours porte son nom.
      </p>
      <button type="submit" disabled={busy || !changed} className="w-fit btn btn-sm">
        Enregistrer la liste
      </button>
    </form>
  );
}
