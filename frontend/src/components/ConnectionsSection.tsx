"use client";

import { useState, type FormEvent } from "react";
import {
  api,
  type AIConnection,
  type AppSettings,
  type ConnectionInput,
  type ConnectionTest,
  type GpuOptions,
  type ProviderKind,
} from "@/lib/api";
import { connectionName, includedNote, providerIcon, rolesUsing } from "@/lib/aiRoles";
import { modelLabel } from "@/lib/models";
import { GpuProviderFields, GpuSessionControls } from "./GpuProvider";
import { ModelPicker } from "./ModelPicker";
import { field, fieldBase, secondaryButton } from "./RolesForm";

const ROLE_TAG = { main: "🧠 principale", light: "🪶 économique", review: "🔎 revue" } as const;

/** Connexions aux IA en cartes ; une carte s'ouvre sur toute la largeur pour être modifiée. */
export function ConnectionsSection({
  settings,
  run,
}: {
  settings: AppSettings;
  /** Lance une action ; false si elle a échoué. */
  run: (action: () => Promise<AppSettings>) => Promise<boolean>;
}) {
  const kinds = new Map(settings.kinds.map((k) => [k.name, k]));
  // Carte ouverte : une connexion à compléter s'ouvre d'elle-même.
  const [open, setOpen] = useState<number | null>(
    () => settings.connections.find((c) => !c.complete && !c.shared_by)?.id ?? null,
  );
  const [picking, setPicking] = useState(settings.connections.length === 0);
  const [adding, setAdding] = useState("");
  const addingKind = kinds.get(adding);
  const disabled = !settings.can_store_keys;

  return (
    <div className="grid gap-3 sm:grid-cols-2">
      {settings.connections.map((c) => {
        const kind = kinds.get(c.kind);
        if (!kind) return null;
        const name = connectionName(c, settings);
        return open === c.id && !c.shared_by ? (
          <div key={c.id} className="sm:col-span-2">
            <ConnectionForm
              kind={kind}
              connection={c}
              name={name}
              disabled={disabled}
              onSave={(value) => run(() => api.saveConnection(c.id, value))}
              onDelete={async () => {
                const ok = await run(() => api.deleteConnection(c.id));
                if (ok) setOpen(null);
                return ok;
              }}
              onCancel={() => setOpen(null)}
            />
          </div>
        ) : (
          <ConnectionCard
            key={c.id}
            connection={c}
            kind={kind}
            name={name}
            roles={rolesUsing(settings, c.id).map((r) => ROLE_TAG[r])}
            onOpen={() => setOpen(c.id)}
          />
        );
      })}

      {addingKind ? (
        <div className="sm:col-span-2">
          <ConnectionForm
            key={`nouvelle-${addingKind.name}`}
            kind={addingKind}
            name={`Nouvelle connexion : ${addingKind.label}`}
            disabled={disabled}
            onSave={async (value) => {
              const ok = await run(() => api.createConnection(addingKind.name, value));
              if (ok) {
                setAdding("");
                setPicking(false);
              }
              return ok;
            }}
            onCancel={() => setAdding("")}
          />
        </div>
      ) : picking ? (
        <div className="grid gap-2 rounded-2xl border border-dashed border-zinc-300 p-4 sm:col-span-2 dark:border-zinc-700">
          <div className="flex items-center justify-between gap-2">
            <p className="text-sm font-medium">Choisis un fournisseur</p>
            {settings.connections.length > 0 && (
              <button type="button" onClick={() => setPicking(false)} className={secondaryButton}>
                Fermer
              </button>
            )}
          </div>
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {settings.kinds.map((k) => (
              <button
                key={k.name}
                type="button"
                disabled={disabled}
                onClick={() => setAdding(k.name)}
                className="flex items-center gap-3 rounded-xl border border-zinc-200 bg-[var(--card)] px-3 py-2.5 text-left text-sm hover:border-indigo-400 disabled:opacity-50 dark:border-zinc-800"
              >
                <span aria-hidden className="text-xl">
                  {providerIcon(k.name)}
                </span>
                <span className="grid min-w-0">
                  <span className="font-medium">{k.label}</span>
                  <span className="truncate text-xs text-zinc-500">
                    {k.secret === "required" ? "avec une clé" : "sans clé obligatoire"}
                    {k.default_model ? ` · ${modelLabel(k.default_model)}` : ""}
                  </span>
                </span>
              </button>
            ))}
          </div>
        </div>
      ) : (
        <button
          type="button"
          disabled={disabled}
          onClick={() => setPicking(true)}
          className="flex min-h-24 items-center justify-center gap-2 rounded-2xl border-2 border-dashed border-zinc-300 text-sm font-medium text-zinc-500 hover:border-indigo-400 hover:text-indigo-600 disabled:opacity-50 dark:border-zinc-700"
        >
          <span aria-hidden className="text-xl">
            ＋
          </span>
          Ajouter une connexion
        </button>
      )}
    </div>
  );
}

function ConnectionCard({
  connection,
  kind,
  name,
  roles,
  onOpen,
}: {
  connection: AIConnection;
  kind: ProviderKind;
  name: string;
  roles: string[];
  onOpen: () => void;
}) {
  return (
    <div className="flex min-w-0 flex-col gap-2 rounded-2xl border border-zinc-200 bg-[var(--card)] p-4 dark:border-zinc-800">
      <div className="flex items-start gap-3">
        <span
          aria-hidden
          className="grid size-10 shrink-0 place-items-center rounded-xl bg-zinc-100 text-xl dark:bg-zinc-800"
        >
          {providerIcon(kind.name)}
        </span>
        <span className="grid min-w-0 flex-1">
          <span className="truncate font-medium">{name}</span>
          {connection.label && <span className="truncate text-xs text-zinc-500">{kind.label}</span>}
          <span className="truncate text-xs text-zinc-500">{modelLabel(connection.model)}</span>
        </span>
        <span className={`tag ${connection.complete ? "tag-moss" : "tag-sun"}`}>
          {connection.shared_by ? "partagée" : connection.complete ? "prête" : "à compléter"}
        </span>
      </div>
      <div className="mt-auto flex flex-wrap items-center gap-2">
        {roles.length > 0 ? (
          roles.map((r) => (
            <span
              key={r}
              className="rounded-full bg-indigo-50 px-2 py-0.5 text-xs text-indigo-700 dark:bg-indigo-950 dark:text-indigo-300"
            >
              {r}
            </span>
          ))
        ) : (
          <span className="text-xs text-zinc-500">
            {connection.shared_by
              ? `prêtée par ${connection.shared_by}`
              : connection.secret_hint
                ? `clé …${connection.secret_hint}`
                : "aucun rôle"}
          </span>
        )}
        {connection.shared_by ? (
          <a href="#partage" className={`${secondaryButton} ml-auto`}>
            Voir la limite
          </a>
        ) : (
          <button type="button" onClick={onOpen} className={`${secondaryButton} ml-auto`}>
            Modifier
          </button>
        )}
      </div>
    </div>
  );
}

function ConnectionForm({
  kind,
  connection,
  name,
  disabled,
  onSave,
  onDelete,
  onCancel,
}: {
  kind: ProviderKind;
  /** Absente : nouvelle connexion. */
  connection?: AIConnection;
  name: string;
  disabled: boolean;
  onSave: (value: ConnectionInput) => Promise<boolean>;
  onDelete?: () => Promise<boolean>;
  onCancel?: () => void;
}) {
  const [label, setLabel] = useState(connection?.label ?? "");
  const [model, setModel] = useState(connection?.model ?? kind.default_model);
  const [url, setUrl] = useState(connection?.base_url ?? "");
  const [secret, setSecret] = useState("");
  const [gpuOptions, setGpuOptions] = useState<GpuOptions>(
    connection?.options ?? { flavor: "auto", hours: 1 },
  );
  const [busy, setBusy] = useState(false);
  const [test, setTest] = useState<ConnectionTest | null>(null);
  const id = `ia-${connection?.id ?? `nouvelle-${kind.name}`}`;
  const gpu = kind.name === "ovh_gpu";
  const needsSecret = kind.secret === "required" && !connection?.secret_hint;
  const ready = model.trim() && (!kind.url_label || url.trim()) && (!needsSecret || secret.trim());

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!ready) return;
    setBusy(true);
    setTest(null);
    const value: ConnectionInput = { label: label.trim(), model: model.trim() };
    if (kind.url_label) value.base_url = url.trim();
    if (secret.trim()) value.secret = secret.trim();
    if (gpu) value.options = gpuOptions;
    if (await onSave(value)) setSecret("");
    setBusy(false);
  };

  const runTest = async () => {
    setBusy(true);
    setTest({ ok: true, message: "Test en cours…" });
    try {
      if (connection) setTest(await api.testConnection(connection.id));
    } catch (e) {
      setTest({ ok: false, message: e instanceof Error ? e.message : String(e) });
    }
    setBusy(false);
  };

  return (
    <form
      onSubmit={submit}
      aria-label={name}
      className="grid gap-3 rounded-2xl border border-indigo-300 bg-[var(--card)] p-4 sm:p-5 dark:border-indigo-800"
    >
      <div className="flex items-start gap-3">
        <span
          aria-hidden
          className="grid size-10 shrink-0 place-items-center rounded-xl bg-zinc-100 text-xl dark:bg-zinc-800"
        >
          {providerIcon(kind.name)}
        </span>
        <span className="grid min-w-0 flex-1">
          <span className="font-medium">{name}</span>
          <span className="text-xs text-zinc-500">
            {!connection
              ? "à configurer"
              : connection.complete
                ? `configurée${connection.secret_hint ? ` · clé …${connection.secret_hint}` : ""}`
                : "à compléter"}
          </span>
        </span>
      </div>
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
      <div className="grid gap-3 sm:grid-cols-2">
        {kind.url_label && (
          <label className="grid gap-1 text-sm sm:col-span-2" htmlFor={`${id}-url`}>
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
              className={`${field} font-mono`}
            />
          </label>
        )}
        <label className="grid gap-1 text-sm" htmlFor={`${id}-label`}>
          Nom (facultatif, pour la reconnaître)
          <input
            id={`${id}-label`}
            maxLength={100}
            placeholder={`ex. ${kind.label} perso`}
            value={label}
            disabled={disabled}
            onChange={(e) => setLabel(e.target.value)}
            className={field}
          />
        </label>
        {!gpu && (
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
              className={`${field} font-mono`}
            />
          </label>
        )}
        {gpu ? (
          <div className="grid gap-2 sm:col-span-2">
            <GpuProviderFields
              model={model}
              options={gpuOptions}
              disabled={disabled}
              onModel={setModel}
              onOptions={setGpuOptions}
            />
          </div>
        ) : (
          <div className="grid gap-1 text-sm sm:col-span-2">
            <label htmlFor={`${id}-model`}>Modèle par défaut</label>
            <ModelPicker
              id={`${id}-model`}
              known={kind.models}
              connectionId={connection?.id}
              placeholder={kind.name === "ollama" ? "ex. qwen3" : "nom du modèle"}
              value={model}
              disabled={disabled}
              onChange={setModel}
              live
              priceNote={includedNote(kind.name)}
              className={`${fieldBase} min-w-40 flex-1 basis-48`}
            />
          </div>
        )}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <button type="submit" disabled={disabled || busy || !ready} className="btn btn-sm">
          Enregistrer
        </button>
        {connection && (
          <button type="button" disabled={busy} onClick={runTest} className={secondaryButton}>
            Tester
          </button>
        )}
        {onCancel && (
          <button type="button" disabled={busy} onClick={onCancel} className={secondaryButton}>
            {connection ? "Fermer" : "Annuler"}
          </button>
        )}
        {kind.secret === "optional" && connection?.secret_hint && (
          <button
            type="button"
            disabled={busy}
            onClick={() =>
              onSave({
                label: connection.label,
                model: connection.model,
                base_url: connection.base_url ?? undefined,
                secret: "",
              })
            }
            className={secondaryButton}
          >
            Retirer le jeton
          </button>
        )}
        {onDelete && (
          <button
            type="button"
            disabled={busy}
            onClick={async () => {
              if (!window.confirm(`Supprimer la connexion « ${name} » ?`)) return;
              setTest(null);
              await onDelete();
            }}
            className={`${secondaryButton} ml-auto text-red-600`}
          >
            Supprimer
          </button>
        )}
      </div>
      {test && (
        <p role="status" className={`text-sm ${test.ok ? "text-emerald-600" : "text-red-600"}`}>
          {test.ok ? "✅" : "❌"} {test.message}
        </p>
      )}
      {gpu && connection && <GpuSessionControls connection={connection} />}
    </form>
  );
}
