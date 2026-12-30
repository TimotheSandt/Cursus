"use client";

import { useState } from "react";
import type { ModelRule } from "@/lib/api";
import { toggleModel } from "@/lib/shares";
import { ModelPicker } from "./ModelPicker";
import { field, fieldBase, secondaryButton } from "./RolesForm";

/** Modèles qu'on permet sur une IA prêtée : tous, seulement certains, ou tous sauf certains. */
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
  const [other, setOther] = useState("");
  const listed = [...known, ...rule.models.filter((m) => !known.includes(m))];
  const only = rule.models_mode === "only";
  const add = () => {
    const name = other.trim();
    if (!name) return;
    if (!rule.models.includes(name)) onChange(toggleModel(rule, name));
    setOther("");
  };
  return (
    <div className="grid gap-2 text-sm">
      <label className="grid gap-1" htmlFor={id}>
        Modèles permis
        <select
          id={id}
          value={rule.models_mode}
          onChange={(e) =>
            onChange({ models_mode: e.target.value as ModelRule["models_mode"], models: rule.models })
          }
          className={`${field} sm:max-w-xs`}
        >
          <option value="all">Tous les modèles</option>
          <option value="only">Seulement ceux que je choisis</option>
          <option value="except">Tous, sauf ceux que j&apos;interdis</option>
        </select>
      </label>
      {rule.models_mode !== "all" && (
        <>
          <div className="flex flex-wrap gap-2" role="group" aria-label={only ? "Permis" : "Interdits"}>
            {listed.map((m) => {
              const on = rule.models.includes(m);
              return (
                <button
                  key={m}
                  type="button"
                  className="chip font-mono"
                  aria-pressed={on}
                  onClick={() => onChange(toggleModel(rule, m))}
                >
                  {on ? (only ? "✓ " : "✕ ") : ""}
                  {m}
                </button>
              );
            })}
          </div>
          <div className="grid gap-1">
            <label htmlFor={`${id}-autre`}>Un autre modèle</label>
            <ModelPicker
              id={`${id}-autre`}
              known={known}
              connectionId={connectionId}
              placeholder="nom du modèle"
              value={other}
              onChange={setOther}
              className={`${fieldBase} min-w-40 flex-1 basis-48 font-mono`}
              actions={
                <button type="button" className={secondaryButton} disabled={!other.trim()} onClick={add}>
                  Ajouter
                </button>
              }
            />
          </div>
          <p className="text-zinc-500">
            {rule.models.length === 0
              ? "Choisis au moins un modèle."
              : only
                ? "Ton ami ne verra que ces modèles."
                : "Ton ami ne pourra pas utiliser ces modèles. Un nouveau modèle du fournisseur sera permis."}
          </p>
        </>
      )}
    </div>
  );
}
