"use client";

import { useSearchParams } from "next/navigation";
import { useCallback, useState, type FormEvent } from "react";
import { api, type AppSettings, type KeyName } from "@/lib/api";
import { useResource } from "@/lib/useResource";
import { ApiStatus } from "./ApiStatus";
import { useAuth } from "./AuthProvider";
import { ErrorBox } from "./ErrorBox";

const KEY_INFO: Record<KeyName, { label: string; url: string; placeholder: string }> = {
  anthropic: {
    label: "Clé API Anthropic (Claude)",
    url: "https://console.anthropic.com/settings/keys",
    placeholder: "sk-ant-…",
  },
  gemini: {
    label: "Clé API Gemini",
    url: "https://aistudio.google.com/apikey",
    placeholder: "AIza…",
  },
};

export function SettingsView() {
  const {
    data: settings,
    error: loadError,
    reload: load,
    setData: setSettings,
  } = useResource(useCallback(() => api.getSettings(), []));
  const [saveError, setError] = useState<string | null>(null);
  const error = loadError ?? saveError;
  const { user } = useAuth();
  const welcome = useSearchParams().get("welcome") === "1";

  const run = async (action: () => Promise<AppSettings>) => {
    setError(null);
    try {
      setSettings(await action());
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  const anyConfigured = settings?.providers.some((p) => p.configured) ?? true;

  return (
    <>
      <h1 className="text-3xl font-bold tracking-tight">Réglages</h1>

      {welcome && (
        <p className="rounded-lg border border-indigo-200 bg-indigo-50 p-4 text-sm dark:border-indigo-900 dark:bg-indigo-950">
          👋 Compte créé ! Pour que l&apos;IA écrive tes cours, ajoute ci-dessous ta propre clé API Anthropic
          (Claude) ou Gemini. Elle est chiffrée sur le serveur et ne sert qu&apos;à ton compte.
        </p>
      )}
      {error && <ErrorBox message={error} onRetry={load} />}

      {settings && (
        <section className="grid gap-3">
          <h2 className="text-xl font-semibold">Tes clés d&apos;IA</h2>
          {!settings.can_store_keys && (
            <p className="text-sm text-amber-600">
              Le serveur n&apos;a pas de SECRET_KEY : impossible d&apos;enregistrer une clé pour
              l&apos;instant.
            </p>
          )}
          {!anyConfigured && (
            <p className="text-sm text-amber-600">
              Aucune IA n&apos;est utilisable : ajoute au moins une clé pour créer des cours.
            </p>
          )}
          {settings.keys.map((k) => (
            <KeyForm
              key={k.name}
              name={k.name}
              isSet={k.is_set}
              hint={k.hint}
              disabled={!settings.can_store_keys}
              onSave={(value) => run(() => api.updateKeys({ [k.name]: value }))}
            />
          ))}
        </section>
      )}

      {settings && (
        <section className="grid gap-3">
          <h2 className="text-xl font-semibold">IA utilisée pour tes cours</h2>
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
                  onChange={() => run(() => api.updateSettings(p.name))}
                  className="mt-1 accent-indigo-600"
                />
                <span>
                  <span className="font-medium">{p.label}</span>
                  <span className="block text-sm text-zinc-500">
                    Modèle : {p.model} ·{" "}
                    {p.configured
                      ? "✅ prêt"
                      : p.user_key
                        ? "❌ ajoute ta clé ci-dessus"
                        : "❌ non configuré sur le serveur (backend/.env)"}
                  </span>
                </span>
              </label>
            ))}
          </fieldset>
        </section>
      )}

      {user?.is_admin && (
        <section className="grid gap-2">
          <h2 className="text-xl font-semibold">État du système</h2>
          <p className="text-sm text-zinc-500">
            Tu es administrateur : tu peux aussi utiliser les clés du serveur (backend/.env).
          </p>
          <ApiStatus />
        </section>
      )}
    </>
  );
}

function KeyForm({
  name,
  isSet,
  hint,
  disabled,
  onSave,
}: {
  name: KeyName;
  isSet: boolean;
  hint: string | null;
  disabled: boolean;
  onSave: (value: string) => Promise<void>;
}) {
  const [value, setValue] = useState("");
  const info = KEY_INFO[name];

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!value.trim()) return;
    await onSave(value.trim());
    setValue("");
  };

  return (
    <form
      onSubmit={submit}
      className="grid gap-2 rounded-lg border border-zinc-200 p-3 dark:border-zinc-800"
      aria-label={info.label}
    >
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <span className="font-medium">{info.label}</span>
        <span className="text-sm text-zinc-500">
          {isSet ? `✅ enregistrée (…${hint})` : "aucune"} ·{" "}
          <a href={info.url} target="_blank" rel="noreferrer" className="text-indigo-600 hover:underline">
            obtenir une clé
          </a>
        </span>
      </div>
      <div className="flex gap-2">
        <input
          type="password"
          autoComplete="off"
          spellCheck={false}
          placeholder={isSet ? "Remplacer par une nouvelle clé" : info.placeholder}
          value={value}
          disabled={disabled}
          onChange={(e) => setValue(e.target.value)}
          aria-label={info.label}
          className="min-w-0 flex-1 rounded-lg border border-zinc-300 px-3 py-1.5 font-mono text-sm dark:border-zinc-700 dark:bg-zinc-900"
        />
        <button
          type="submit"
          disabled={disabled || !value.trim()}
          className="rounded-lg bg-indigo-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
        >
          Enregistrer
        </button>
        {isSet && (
          <button
            type="button"
            disabled={disabled}
            onClick={() => onSave("")}
            className="rounded-lg border border-zinc-300 px-3 py-1.5 text-sm hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800"
          >
            Supprimer
          </button>
        )}
      </div>
    </form>
  );
}
