"use client";

import { useState } from "react";
import type { ModelRule } from "@/lib/api";
import { modelLabel, priceText } from "@/lib/models";
import { toggleModel } from "@/lib/shares";
import { useConnectionModels } from "@/lib/useConnectionModels";
import { ModelPicker } from "./ModelPicker";
import { field } from "./RolesForm";

/** Modèles qu'on permet sur une IA prêtée : tous, seulement certains, ou tous sauf certains. La
 * liste part vide ; on y ajoute des modèles avec la recherche. */
export function ModelRuleField({
  id,
  rule,
  onChange,
  known,
  connectionId,
}: {
  id: string;
  rule: ModelRule;
  onChange: (rule: ModelRule) => void;
  /** Modèles connus du fournisseur. */
  known: string[];
  connectionId: number;
}) {
  const { prices, ready } = useConnectionModels(connectionId, known);
  // Une liste par choix : passer de « seulement » à « sauf » ne retourne pas le sens de la liste.
  const [lists, setLists] = useState<Partial<Record<ModelRule["models_mode"], string[]>>>({});
  const only = rule.models_mode === "only";
  return (
    <div className="grid gap-3 text-sm">
      <label className="grid gap-1" htmlFor={id}>
        Modèles permis
        <select
          id={id}
          value={rule.models_mode}
          onChange={(e) => {
            const mode = e.target.value as ModelRule["models_mode"];
            setLists({ ...lists, [rule.models_mode]: rule.models });
            onChange({ models_mode: mode, models: lists[mode] ?? [] });
          }}
          className={`${field} sm:max-w-xs`}
        >
          <option value="all">Tous les modèles</option>
          <option value="only">Seulement ceux que je choisis</option>
          <option value="except">Tous, sauf ceux que j&apos;interdis</option>
        </select>
      </label>
      {rule.models_mode !== "all" && (
        <>
          {rule.models.length > 0 && (
            <ul
              aria-label={only ? "Modèles permis" : "Modèles interdits"}
              className="grid divide-y divide-zinc-200 rounded-xl border border-zinc-200 dark:divide-zinc-700 dark:border-zinc-700"
            >
              {rule.models.map((name) => (
                <li key={name} className="flex items-center gap-3 px-3 py-2">
                  <span className="flex min-w-0 flex-1 flex-wrap items-baseline justify-between gap-x-3">
                    <span className="min-w-0 font-medium break-words" title={name}>
                      {modelLabel(name)}
                    </span>
                    <span className="text-xs text-zinc-500 tabular-nums">
                      {ready ? priceText(prices[name]) : "…"}
                    </span>
                  </span>
                  <button
                    type="button"
                    aria-label={`Retirer ${modelLabel(name)}`}
                    title="Retirer"
                    className="grid size-8 shrink-0 place-items-center rounded-lg hover:bg-zinc-100 dark:hover:bg-zinc-800"
                    onClick={() => onChange(toggleModel(rule, name))}
                  >
                    ✕
                  </button>
                </li>
              ))}
            </ul>
          )}
          <label className="grid gap-1" htmlFor={`${id}-recherche`}>
            {only ? "Ajouter un modèle permis" : "Ajouter un modèle interdit"}
            <ModelPicker
              id={`${id}-recherche`}
              adding
              label={only ? "Ajouter un modèle permis" : "Ajouter un modèle interdit"}
              value=""
              exclude={rule.models}
              known={known}
              connectionId={connectionId}
              placeholder="Cherche un modèle"
              onChange={(name) => onChange(toggleModel(rule, name))}
              className={field}
            />
          </label>
          <p className="text-zinc-500">
            {rule.models.length === 0
              ? "Ajoute au moins un modèle."
              : `${
                  only
                    ? "Ton ami ne verra que ces modèles."
                    : "Ton ami ne pourra pas utiliser ces modèles. Un nouveau modèle du fournisseur sera permis."
                } Prix pour 1 million de tokens.`}
          </p>
        </>
      )}
    </div>
  );
}
