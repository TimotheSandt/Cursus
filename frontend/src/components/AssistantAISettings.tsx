"use client";

import { useState } from "react";
import type { AppSettings, AssistantUse, UsesInput } from "@/lib/api";
import { ASSISTANT_USES, aiLabel, usesDraft, usesInput } from "@/lib/assistantAI";
import { AIBox, field, SaveBar } from "./RolesForm";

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
      <p className="text-sm text-zinc-500">
        L&apos;IA que chaque assistant prend par défaut, choisie dans ta liste d&apos;IA de secours (dans son
        ordre). Tu peux en changer pendant la discussion.
      </p>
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
  const saved = usesDraft(settings);
  const [draft, setDraft] = useState(saved);
  const [busy, setBusy] = useState(false);
  const changed = JSON.stringify(draft) !== JSON.stringify(saved);
  const lost = (use: AssistantUse) => Boolean(settings.uses[use]) && saved[use] === "";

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
      <div className="grid gap-4 md:grid-cols-2">
        {ASSISTANT_USES.map(({ use, icon, label, hint, inherit }) => (
          <AIBox key={use} icon={icon} title={label} help={hint}>
            <label className="grid gap-1 text-sm font-medium" htmlFor={`use-${use}`}>
              IA par défaut
              <select
                id={`use-${use}`}
                className={`${field} font-normal`}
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
            </label>
            {lost(use) && (
              <p className="text-xs text-amber-600">
                L&apos;IA choisie n&apos;est plus dans ta liste d&apos;IA de secours : {inherit} la remplace.
              </p>
            )}
          </AIBox>
        ))}
      </div>
      <SaveBar
        changed={changed}
        busy={busy}
        onCancel={() => setDraft(saved)}
        label="Enregistrer les assistants"
        savedText="IA des assistants enregistrées."
      />
    </form>
  );
}
