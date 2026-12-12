"use client";

import { useSearchParams } from "next/navigation";
import { useCallback, useState, type FormEvent } from "react";
import { api, type AIConnection, type AppSettings, type ConnectionTest, type ProviderKind } from "@/lib/api";
import { useResource } from "@/lib/useResource";
import { ApiStatus } from "./ApiStatus";
import { useAuth } from "./AuthProvider";
import { ErrorBox } from "./ErrorBox";

const input =
  "min-w-0 rounded-lg border border-zinc-300 px-3 py-1.5 text-sm dark:border-zinc-700 dark:bg-zinc-900";
const secondaryButton =
  "rounded-lg border border-zinc-300 px-3 py-1.5 text-sm hover:bg-zinc-100 disabled:opacity-50 dark:border-zinc-700 dark:hover:bg-zinc-800";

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

  /** Lance une action ; renvoie false si elle a échoué (message affiché en haut). */
  const run = async (action: () => Promise<AppSettings>) => {
    setError(null);
    try {
      setSettings(await action());
      return true;
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      return false;
    }
  };

  const labels = new Map(settings?.kinds.map((k) => [k.name, k.label]));
  const byKind = new Map(settings?.connections.map((c) => [c.kind, c]));

  return (
    <>
      <h1 className="text-3xl font-bold tracking-tight">Réglages</h1>

      {welcome && (
        <p className="rounded-lg border border-indigo-200 bg-indigo-50 p-4 text-sm dark:border-indigo-900 dark:bg-indigo-950">
          👋 Compte créé ! Pour que l&apos;IA écrive tes cours, configure ci-dessous au moins un fournisseur
          d&apos;IA (clé API, Ollama sur ton ordinateur…). Tes clés sont chiffrées sur le serveur et ne
          servent qu&apos;à ton compte.
        </p>
      )}
      {error && <ErrorBox message={error} onRetry={load} />}

      {settings && (
        <section className="grid gap-3">
          <h2 className="text-xl font-semibold">IA utilisée pour tes cours</h2>
          {settings.connections.length === 0 ? (
            <p className="text-sm text-amber-600">
              Aucun fournisseur configuré : ajoute-en un ci-dessous pour créer des cours.
            </p>
          ) : (
            <fieldset className="grid gap-2">
              <legend className="sr-only">Fournisseur d&apos;IA utilisé</legend>
              {settings.connections.map((c) => (
                <label
                  key={c.kind}
                  className="flex items-start gap-3 rounded-lg border border-zinc-200 p-3 dark:border-zinc-800"
                >
                  <input
                    type="radio"
                    name="provider"
                    value={c.kind}
                    checked={settings.provider === c.kind}
                    onChange={() => run(() => api.updateSettings(c.kind))}
                    className="mt-1 accent-indigo-600"
                  />
                  <span>
                    <span className="font-medium">{labels.get(c.kind) ?? c.kind}</span>
                    <span className="block text-sm text-zinc-500">
                      Modèle : {c.model} · {c.complete ? "✅ prêt" : "⚠️ configuration incomplète"}
                    </span>
                  </span>
                </label>
              ))}
            </fieldset>
          )}
        </section>
      )}

      {settings && (
        <section className="grid gap-3">
          <h2 className="text-xl font-semibold">Tes fournisseurs d&apos;IA</h2>
          {!settings.can_store_keys && (
            <p className="text-sm text-amber-600">
              Le serveur n&apos;a pas de SECRET_KEY : impossible d&apos;enregistrer une clé pour
              l&apos;instant.
            </p>
          )}
          {settings.kinds.map((kind) => (
            <ConnectionForm
              key={kind.name}
              kind={kind}
              connection={byKind.get(kind.name)}
              disabled={!settings.can_store_keys}
              onSave={(value) => run(() => api.saveConnection(kind.name, value))}
              onDelete={() => run(() => api.deleteConnection(kind.name))}
            />
          ))}
        </section>
      )}

      {user?.is_admin && (
        <section className="grid gap-2">
          <h2 className="text-xl font-semibold">État du système</h2>
          <ApiStatus />
        </section>
      )}
    </>
  );
}

function ConnectionForm({
  kind,
  connection,
  disabled,
  onSave,
  onDelete,
}: {
  kind: ProviderKind;
  connection: AIConnection | undefined;
  disabled: boolean;
  onSave: (value: { model: string; base_url?: string; secret?: string }) => Promise<boolean>;
  onDelete: () => Promise<boolean>;
}) {
  const [model, setModel] = useState(connection?.model ?? kind.default_model);
  const [url, setUrl] = useState(connection?.base_url ?? "");
  const [secret, setSecret] = useState("");
  const [busy, setBusy] = useState(false);
  const [test, setTest] = useState<ConnectionTest | null>(null);
  const id = `ia-${kind.name}`;
  const needsSecret = kind.secret === "required" && !connection?.secret_hint;
  const ready = model.trim() && (!kind.url_label || url.trim()) && (!needsSecret || secret.trim());

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!ready) return;
    setBusy(true);
    setTest(null);
    const value: { model: string; base_url?: string; secret?: string } = { model: model.trim() };
    if (kind.url_label) value.base_url = url.trim();
    if (secret.trim()) value.secret = secret.trim();
    if (await onSave(value)) setSecret("");
    setBusy(false);
  };

  const runTest = async () => {
    setBusy(true);
    setTest({ ok: true, message: "Test en cours…" });
    try {
      setTest(await api.testConnection(kind.name));
    } catch (e) {
      setTest({ ok: false, message: e instanceof Error ? e.message : String(e) });
    }
    setBusy(false);
  };

  return (
    <details
      open={Boolean(connection)}
      className="rounded-lg border border-zinc-200 p-3 dark:border-zinc-800"
    >
      <summary className="flex cursor-pointer flex-wrap items-baseline justify-between gap-2">
        <span className="font-medium">{kind.label}</span>
        <span className="text-sm text-zinc-500">
          {!connection
            ? "non configuré"
            : connection.complete
              ? `✅ configuré${connection.secret_hint ? ` (…${connection.secret_hint})` : ""}`
              : "⚠️ à compléter"}
        </span>
      </summary>
      <form onSubmit={submit} className="mt-3 grid gap-2" aria-label={kind.label}>
        {(kind.hint || kind.help_url) && (
          <p className="text-sm text-zinc-500">
            {kind.hint}{" "}
            {kind.help_url && (
              <a
                href={kind.help_url}
                target="_blank"
                rel="noreferrer"
                className="text-indigo-600 hover:underline"
              >
                {kind.secret === "required" ? "Obtenir une clé" : "Documentation"}
              </a>
            )}
          </p>
        )}
        {kind.url_label && (
          <label className="grid gap-1 text-sm" htmlFor={`${id}-url`}>
            {kind.url_label}
            <input
              id={`${id}-url`}
              type="url"
              inputMode="url"
              spellCheck={false}
              placeholder="https://…"
              value={url}
              disabled={disabled}
              onChange={(e) => setUrl(e.target.value)}
              className={`${input} font-mono`}
            />
          </label>
        )}
        <label className="grid gap-1 text-sm" htmlFor={`${id}-model`}>
          Modèle
          <input
            id={`${id}-model`}
            spellCheck={false}
            placeholder={kind.name === "ollama" ? "ex. qwen3" : "nom du modèle"}
            value={model}
            disabled={disabled}
            onChange={(e) => setModel(e.target.value)}
            className={`${input} font-mono`}
          />
        </label>
        <label className="grid gap-1 text-sm" htmlFor={`${id}-secret`}>
          {kind.secret_label}
          <input
            id={`${id}-secret`}
            type="password"
            autoComplete="off"
            spellCheck={false}
            placeholder={connection?.secret_hint ? "Laisser vide pour garder l'actuel" : ""}
            value={secret}
            disabled={disabled}
            onChange={(e) => setSecret(e.target.value)}
            className={`${input} font-mono`}
          />
        </label>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="submit"
            disabled={disabled || busy || !ready}
            className="rounded-lg bg-indigo-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
          >
            Enregistrer
          </button>
          {connection && (
            <>
              <button type="button" disabled={busy} onClick={runTest} className={secondaryButton}>
                Tester
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={async () => {
                  setTest(null);
                  if (await onDelete()) {
                    setModel(kind.default_model);
                    setUrl("");
                  }
                }}
                className={secondaryButton}
              >
                Supprimer
              </button>
            </>
          )}
          {kind.secret === "optional" && connection?.secret_hint && (
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                onSave({ model: connection.model, base_url: connection.base_url ?? undefined, secret: "" })
              }
              className={secondaryButton}
            >
              Retirer le jeton
            </button>
          )}
        </div>
        {test && (
          <p role="status" className={`text-sm ${test.ok ? "text-emerald-600" : "text-red-600"}`}>
            {test.ok ? "✅" : "❌"} {test.message}
          </p>
        )}
      </form>
    </details>
  );
}
