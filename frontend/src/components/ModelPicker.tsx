"use client";

import { useState, type ReactNode } from "react";
import { api } from "@/lib/api";
import { modelChoices } from "@/lib/models";

// Listes déjà lues, par connexion : partagées entre les champs de la page.
const fetched = new Map<number, string[]>();

type Props = {
  id: string;
  value: string;
  onChange: (value: string) => void;
  /** Modèles connus du fournisseur. */
  known: string[];
  /** Connexion enregistrée : permet de demander la liste au fournisseur. */
  connectionId?: number;
  placeholder?: string;
  disabled?: boolean;
  className?: string;
  /** Boutons ajoutés sur la même ligne que le champ (ex. « Tester »). */
  actions?: ReactNode;
};

/** Champ « modèle » avec les modèles proposés (connus, puis ceux du fournisseur). */
export function ModelPicker({
  id,
  value,
  onChange,
  known,
  connectionId,
  placeholder,
  disabled,
  className,
  actions,
}: Props) {
  const [loaded, setLoaded] = useState<string[] | undefined>(() =>
    connectionId === undefined ? undefined : fetched.get(connectionId),
  );
  const [status, setStatus] = useState<string | null>(null);
  const choices = modelChoices(known, loaded);

  const load = async () => {
    if (connectionId === undefined) return;
    setStatus("Lecture de la liste…");
    try {
      const result = await api.connectionModels(connectionId);
      if (result.error) {
        setStatus(`Liste du fournisseur indisponible : ${result.error}`);
        return;
      }
      fetched.set(connectionId, result.models);
      setLoaded(result.models);
      setStatus(`${result.models.length} modèle${result.models.length > 1 ? "s" : ""} chez le fournisseur.`);
    } catch (e) {
      setStatus(e instanceof Error ? e.message : String(e));
    }
  };

  return (
    <span className="grid gap-1">
      <span className="flex flex-wrap items-center gap-1">
        <input
          id={id}
          list={`${id}-choices`}
          spellCheck={false}
          autoComplete="off"
          placeholder={placeholder}
          value={value}
          disabled={disabled}
          onChange={(e) => onChange(e.target.value)}
          className={className}
        />
        {connectionId !== undefined && (
          <button
            type="button"
            disabled={disabled}
            onClick={load}
            title="Demander au fournisseur la liste de ses modèles"
            className="rounded-lg border border-zinc-300 px-2 py-1 text-xs hover:border-indigo-400 disabled:opacity-50 dark:border-zinc-700"
          >
            ↻ Modèles
          </button>
        )}
        {actions}
      </span>
      <datalist id={`${id}-choices`}>
        {choices.map((m) => (
          <option key={m} value={m} />
        ))}
      </datalist>
      {status && <span className="text-xs text-zinc-500">{status}</span>}
    </span>
  );
}
