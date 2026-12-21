"use client";

import { useState } from "react";
import type { AppSettings, AssistantUse, UsesInput } from "@/lib/api";
import { ASSISTANT_USES, aiLabel, usesDraft, usesInput } from "@/lib/assistantAI";

/**
 * Réglages : IA par défaut de chaque assistant (révision, révision d'examen, discussion),
 * choisie parmi les IA de secours, dans leur ordre. Modifiable ensuite dans chaque discussion.
 */
export function AssistantAISettings({
  settings,
  onSave,
}: {
  settings: AppSettings;
  onSave: (input: UsesInput) => Promise<boolean>;
}) {
  if (settings.connections.length === 0) return null;
  return (
    <section className="sheet" aria-labelledby="assistant-ai-title">
      <h2 id="assistant-ai-title" className="sheet-title">
        IA des assistants
      </h2>
      <UsesForm key={JSON.stringify(usesDraft(settings))} settings={settings} onSave={onSave} />
    </section>
  );
}

function UsesForm({
  settings,
  onSave,
}: {
  settings: AppSettings;
  onSave: (input: UsesInput) => Promise<boolean>;
}) {
  const [draft, setDraft] = useState(() => usesDraft(settings));
  const [busy, setBusy] = useState(false);
  const changed = JSON.stringify(draft) !== JSON.stringify(usesDraft(settings));
  const lost = (use: AssistantUse) => Boolean(settings.uses[use]) && usesDraft(settings)[use] === "";

  return (
    <form
      className="grid gap-4"
      onSubmit={async (event) => {
        event.preventDefault();
        setBusy(true);
        await onSave(usesInput(settings.fallbacks, draft));
        setBusy(false);
      }}
    >
      <p className="text-sm text-zinc-500">
        L&apos;IA que chaque assistant prend par défaut, choisie dans ta liste d&apos;IA de secours (dans son
        ordre). Tu peux en changer pendant la discussion.
      </p>
      {ASSISTANT_USES.map(({ use, label, hint, inherit }) => (
        <label key={use} className="grid gap-1 text-sm">
          <span className="font-medium">{label}</span>
          <span className="text-xs text-zinc-500">{hint}</span>
          <select
            className="input text-sm"
            value={draft[use]}
            onChange={(e) => setDraft((d) => ({ ...d, [use]: e.target.value }))}
          >
            <option value="">Comme {inherit}</option>
            {settings.fallbacks.map((f, i) => (
              <option key={`${f.connection_id}:${f.model}`} value={`${f.connection_id}:${f.model}`}>
                {i + 1}. {aiLabel(f, settings)}
              </option>
            ))}
          </select>
          {lost(use) && (
            <span className="text-xs text-amber-600">
              L&apos;IA choisie n&apos;est plus dans ta liste d&apos;IA de secours : {inherit} la remplace.
            </span>
          )}
        </label>
      ))}
      <div>
        <button type="submit" className="btn" disabled={busy || !changed}>
          {busy ? "Enregistrement…" : "Enregistrer"}
        </button>
      </div>
    </form>
  );
}
