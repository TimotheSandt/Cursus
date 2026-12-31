"use client";

import { useCallback } from "react";
import { api, type AIPick, type AssistantUse } from "@/lib/api";
import { aiLabel, defaultAILabel, pickFromKey, pickKey } from "@/lib/assistantAI";
import { useResource } from "@/lib/useResource";

/**
 * Choix de l'IA dans une discussion : celle des réglages, ou une autre IA de la liste du compte
 * (dans leur ordre, avec le fournisseur). Rien n'est affiché tant que la liste n'est pas lue.
 */
export function AIPicker({
  use,
  value,
  onChange,
  disabled = false,
  className = "",
}: {
  use: AssistantUse;
  value: AIPick | null;
  onChange: (pick: AIPick | null) => void;
  disabled?: boolean;
  className?: string;
}) {
  const { data: settings } = useResource(useCallback(() => api.getSettings(), []));
  if (!settings || settings.fallbacks.length === 0) return null;
  const key = pickKey(value);
  const known = settings.fallbacks.some((f) => pickKey(f) === key);
  return (
    <label className={`flex min-w-0 items-center gap-2 text-xs text-zinc-500 ${className}`}>
      <span aria-hidden>🤖</span>
      <span className="sr-only">IA de la discussion</span>
      <select
        aria-label="IA de la discussion"
        className="input min-w-0 max-w-full truncate py-1 text-xs"
        value={known ? key : ""}
        disabled={disabled}
        onChange={(e) => onChange(pickFromKey(settings.fallbacks, e.target.value))}
      >
        <option value="">Réglages : {defaultAILabel(settings, use)}</option>
        {settings.fallbacks.map((f, i) => (
          <option key={pickKey(f)} value={pickKey(f)}>
            {i + 1}. {aiLabel(f, settings)}
          </option>
        ))}
      </select>
    </label>
  );
}
