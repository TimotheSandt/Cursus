"use client";

import { useCallback, useState } from "react";
import { api } from "@/lib/api";
import { useResource } from "@/lib/useResource";
import { ApiStatus } from "./ApiStatus";
import { ErrorBox } from "./ErrorBox";

export function SettingsView() {
  const {
    data: settings,
    error: loadError,
    reload: load,
    setData: setSettings,
  } = useResource(useCallback(() => api.getSettings(), []));
  const [saveError, setError] = useState<string | null>(null);
  const error = loadError ?? saveError;

  const choose = async (provider: string) => {
    setError(null);
    try {
      setSettings(await api.updateSettings(provider));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  return (
    <>
      <h1 className="text-3xl font-bold tracking-tight">Réglages</h1>

      <section className="grid gap-3">
        <h2 className="text-xl font-semibold">Fournisseur d&apos;IA</h2>
        {error && <ErrorBox message={error} onRetry={load} />}
        {settings && (
          <fieldset className="grid gap-2">
            <legend className="sr-only">Fournisseur d&apos;IA</legend>
            {settings.providers.map((p) => (
              <label
                key={p.name}
                className="flex items-start gap-3 rounded-lg border border-zinc-200 p-3 dark:border-zinc-800"
              >
                <input
                  type="radio"
                  name="provider"
                  value={p.name}
                  checked={settings.provider === p.name}
                  onChange={() => choose(p.name)}
                  className="mt-1 accent-indigo-600"
                />
                <span>
                  <span className="font-medium">{p.label}</span>
                  <span className="block text-sm text-zinc-500">
                    Modèle : {p.model} ·{" "}
                    {p.configured ? "✅ configuré" : "❌ non configuré (voir backend/.env)"}
                  </span>
                </span>
              </label>
            ))}
          </fieldset>
        )}
      </section>

      <section className="grid gap-2">
        <h2 className="text-xl font-semibold">État du système</h2>
        <ApiStatus />
      </section>
    </>
  );
}
