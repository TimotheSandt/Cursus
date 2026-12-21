"use client";

import { useSearchParams } from "next/navigation";
import { useCallback, useState, type FormEvent } from "react";
import {
  api,
  LEVEL_LABELS,
  MAX_REVIEW_ITERATIONS,
  type AIConnection,
  type AIRoleName,
  type AppSettings,
  type ConnectionInput,
  type GpuOptions,
  type GenerationUnit,
  type ConnectionTest,
  type Level,
  type ProviderKind,
  type ReviewScope,
  type RolesInput,
} from "@/lib/api";
import {
  connectionName,
  draftFrom,
  GENERATION_UNITS,
  LEVEL_ORDER,
  orderedRange,
  REVIEW_SCOPES,
  ROLE_NAMES,
  rolesInput,
  type RoleDraft,
  type RolesDraft,
} from "@/lib/aiRoles";
import { fallbacksDraft } from "@/lib/fallbacks";
import { useResource } from "@/lib/useResource";
import { ApiStatus } from "./ApiStatus";
import { useAuth } from "./AuthProvider";
import { CloudSettingsSection } from "./CloudSettingsSection";
import { GpuProviderFields, GpuSessionControls } from "./GpuProvider";
import { LearnerSettingsSection } from "./LearnerSettingsForm";
import { WorkshopSettingsSection } from "./WorkshopSettingsSection";
import { ErrorBox } from "./ErrorBox";
import { FallbacksForm } from "./FallbacksForm";
import { ModelPicker } from "./ModelPicker";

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
  const [adding, setAdding] = useState("");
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

  const kinds = new Map(settings?.kinds.map((k) => [k.name, k]));
  const addingKind = kinds.get(adding);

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
        <section className="sheet">
          <h2 className="sheet-title">Tes connexions aux IA</h2>
          <p className="text-sm text-zinc-500">
            Une connexion = une clé (ou une adresse) chez un fournisseur. Tu peux en avoir plusieurs chez le
            même fournisseur, et utiliser plusieurs modèles avec la même clé (choix par rôle ci-dessous).
          </p>
          {!settings.can_store_keys && (
            <p className="text-sm text-amber-600">
              Le serveur n&apos;a pas de SECRET_KEY : impossible d&apos;enregistrer une clé pour
              l&apos;instant.
            </p>
          )}
          {settings.connections.map((c) => {
            const kind = kinds.get(c.kind);
            return (
              kind && (
                <ConnectionForm
                  key={c.id}
                  kind={kind}
                  connection={c}
                  name={connectionName(c, settings)}
                  disabled={!settings.can_store_keys}
                  onSave={(value) => run(() => api.saveConnection(c.id, value))}
                  onDelete={() => run(() => api.deleteConnection(c.id))}
                />
              )
            );
          })}
          <div className="flex flex-wrap items-center gap-2">
            <label className="text-sm" htmlFor="ia-ajout">
              Ajouter une connexion :
            </label>
            <select
              id="ia-ajout"
              value={adding}
              disabled={!settings.can_store_keys}
              onChange={(e) => setAdding(e.target.value)}
              className={input}
            >
              <option value="">choisir un fournisseur…</option>
              {settings.kinds.map((k) => (
                <option key={k.name} value={k.name}>
                  {k.label}
                </option>
              ))}
            </select>
          </div>
          {addingKind && (
            <ConnectionForm
              key={`nouvelle-${addingKind.name}`}
              kind={addingKind}
              name={`Nouvelle connexion : ${addingKind.label}`}
              disabled={!settings.can_store_keys}
              onSave={async (value) => {
                const ok = await run(() => api.createConnection(addingKind.name, value));
                if (ok) setAdding("");
                return ok;
              }}
              onCancel={() => setAdding("")}
            />
          )}
        </section>
      )}

      {settings && (
        <section className="sheet">
          <h2 className="sheet-title">Tes IA par rôle</h2>
          {settings.connections.length === 0 ? (
            <p className="text-sm text-amber-600">
              Aucun fournisseur configuré : ajoute une connexion ci-dessus pour créer des cours.
            </p>
          ) : (
            <RolesForm
              key={JSON.stringify(draftFrom(settings))}
              settings={settings}
              onSave={(roles) => run(() => api.updateRoles(roles))}
            />
          )}
        </section>
      )}

      {settings && settings.connections.length > 0 && (
        <section className="sheet">
          <h2 className="sheet-title">Tes IA de secours</h2>
          <FallbacksForm
            key={JSON.stringify(fallbacksDraft(settings))}
            settings={settings}
            onSave={(value) => run(() => api.updateFallbacks(value))}
          />
        </section>
      )}

      <LearnerSettingsSection />

      {user?.is_admin && <CloudSettingsSection />}
      <WorkshopSettingsSection />

      {user?.is_admin && (
        <section className="sheet">
          <h2 className="sheet-title">État du système</h2>
          <ApiStatus />
        </section>
      )}
    </>
  );
}

const ROLE_TEXT: Record<AIRoleName, { title: string; help: string; none: string }> = {
  main: {
    title: "🧠 IA principale",
    help: "Écrit toujours le plan du cours et l'examen final, et les leçons qui ne sont pas confiées à l'IA économique. Répond aussi dans le tuteur.",
    none: "automatique (première connexion prête)",
  },
  light: {
    title: "🪶 IA économique (facultative)",
    help: "Écrit les leçons et tests des modules simples, pour dépenser moins. Le plan et l'examen restent à l'IA principale.",
    none: "aucune (tout par l'IA principale)",
  },
  review: {
    title: "🔎 IA de revue (facultative)",
    help: "Relit les leçons : signale les erreurs et ce qui gêne l'apprentissage, propose des améliorations et des idées d'exercices sympas.",
    none: "aucune (pas de relecture)",
  },
};

function RolesForm({
  settings,
  onSave,
}: {
  settings: AppSettings;
  onSave: (roles: RolesInput) => Promise<boolean>;
}) {
  const [draft, setDraft] = useState<RolesDraft>(() => draftFrom(settings));
  const [busy, setBusy] = useState(false);
  const [test, setTest] = useState<Partial<Record<AIRoleName, ConnectionTest>>>({});
  const changed = JSON.stringify(rolesInput(draft)) !== JSON.stringify(rolesInput(draftFrom(settings)));
  const levels = Object.keys(LEVEL_LABELS) as Level[];

  const setRole = (name: AIRoleName, value: Partial<RoleDraft>) =>
    setDraft((d) => ({ ...d, [name]: { ...d[name], ...value } }));

  const runTest = async (name: AIRoleName) => {
    const { connection, model } = draft[name];
    if (!connection) return;
    setTest((t) => ({ ...t, [name]: { ok: true, message: "Test en cours…" } }));
    let result: ConnectionTest;
    try {
      result = await api.testConnection(Number(connection), model.trim() || undefined);
    } catch (e) {
      result = { ok: false, message: e instanceof Error ? e.message : String(e) };
    }
    setTest((t) => ({ ...t, [name]: result }));
  };

  return (
    <form
      className="grid gap-3"
      onSubmit={async (event) => {
        event.preventDefault();
        setBusy(true);
        await onSave(rolesInput(draft));
        setBusy(false);
      }}
    >
      {ROLE_NAMES.map((name) => {
        const text = ROLE_TEXT[name];
        const role = draft[name];
        const conn = settings.connections.find((c) => String(c.id) === role.connection);
        const result = test[name];
        return (
          <fieldset
            key={name}
            className="grid gap-2 rounded-lg border border-zinc-200 p-3 dark:border-zinc-800"
          >
            <legend className="px-1 font-medium">{text.title}</legend>
            <p className="text-sm text-zinc-500">{text.help}</p>
            <div className="flex flex-wrap items-end gap-2">
              <label className="grid gap-1 text-sm" htmlFor={`role-${name}`}>
                Connexion
                <select
                  id={`role-${name}`}
                  value={role.connection}
                  onChange={(e) => setRole(name, { connection: e.target.value })}
                  className={input}
                >
                  <option value="">{text.none}</option>
                  {settings.connections.map((c) => (
                    <option key={c.id} value={c.id} disabled={!c.complete}>
                      {connectionName(c, settings)}
                      {c.complete ? "" : " (à compléter)"}
                    </option>
                  ))}
                </select>
              </label>
              {conn && (
                <>
                  <label className="grid gap-1 text-sm" htmlFor={`role-${name}-model`}>
                    Modèle (vide : celui de la connexion)
                    <ModelPicker
                      key={conn.id}
                      id={`role-${name}-model`}
                      known={settings.kinds.find((k) => k.name === conn.kind)?.models ?? []}
                      connectionId={conn.id}
                      placeholder={conn.model}
                      value={role.model}
                      onChange={(model) => setRole(name, { model })}
                      className={`${input} font-mono`}
                    />
                  </label>
                  <button type="button" onClick={() => runTest(name)} className={secondaryButton}>
                    Tester
                  </button>
                </>
              )}
            </div>
            {name === "light" && conn && (
              <>
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  <label htmlFor="role-light-min">Leçons et tests des niveaux de</label>
                  <select
                    id="role-light-min"
                    value={draft.lightMinLevel}
                    onChange={(e) => {
                      const [min, max] = orderedRange(e.target.value as Level, draft.lightMaxLevel);
                      setDraft((d) => ({ ...d, lightMinLevel: min, lightMaxLevel: max }));
                    }}
                    className={input}
                  >
                    {levels.map((level) => (
                      <option key={level} value={level}>
                        {LEVEL_LABELS[level]}
                      </option>
                    ))}
                  </select>
                  <label htmlFor="role-light-max">à</label>
                  <select
                    id="role-light-max"
                    value={draft.lightMaxLevel}
                    onChange={(e) => setDraft((d) => ({ ...d, lightMaxLevel: e.target.value as Level }))}
                    className={input}
                  >
                    {levels
                      .filter(
                        (level) => LEVEL_ORDER.indexOf(level) >= LEVEL_ORDER.indexOf(draft.lightMinLevel),
                      )
                      .map((level) => (
                        <option key={level} value={level}>
                          {LEVEL_LABELS[level]}
                        </option>
                      ))}
                  </select>
                </div>
                <label className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={draft.lightAuto}
                    onChange={(e) => setDraft((d) => ({ ...d, lightAuto: e.target.checked }))}
                    className="accent-indigo-600"
                  />
                  L&apos;IA principale peut aussi lui confier des modules plus avancés qu&apos;elle juge
                  simples (jamais le niveau expert)
                </label>
              </>
            )}
            {name === "review" && conn && (
              <>
                <label className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={draft.reviewAuto}
                    onChange={(e) => setDraft((d) => ({ ...d, reviewAuto: e.target.checked }))}
                    className="accent-indigo-600"
                  />
                  Relire le contenu dès qu&apos;il est écrit (sinon : bouton « Faire relire » dans la leçon)
                </label>
                <label className="flex flex-wrap items-center gap-2 text-sm" htmlFor="role-review-scope">
                  L&apos;IA de revue lit d&apos;un coup
                  <select
                    id="role-review-scope"
                    value={draft.reviewScope}
                    onChange={(e) => setDraft((d) => ({ ...d, reviewScope: e.target.value as ReviewScope }))}
                    className={input}
                  >
                    {REVIEW_SCOPES.map((scope) => (
                      <option key={scope.value} value={scope.value}>
                        {scope.label}
                      </option>
                    ))}
                  </select>
                </label>
                <p className="text-xs text-zinc-500">
                  Lire tout un niveau (ou tout le cours, ou toute une section) lui permet de juger aussi la
                  progression : répétitions, notion utilisée avant d&apos;être expliquée, test qui porte sur
                  ce qui n&apos;a pas été vu. La relecture ne part qu&apos;une fois tout ce contenu écrit.
                </p>
                <label className="flex flex-wrap items-center gap-2 text-sm" htmlFor="role-review-iterations">
                  Nombre d&apos;allers-retours max avec l&apos;IA qui a écrit la leçon
                  <input
                    id="role-review-iterations"
                    type="number"
                    min={0}
                    max={MAX_REVIEW_ITERATIONS}
                    value={draft.reviewIterations}
                    onChange={(e) =>
                      setDraft((d) => ({
                        ...d,
                        reviewIterations: Math.min(
                          MAX_REVIEW_ITERATIONS,
                          Math.max(0, Math.trunc(Number(e.target.value) || 0)),
                        ),
                      }))
                    }
                    className={`${input} w-20`}
                  />
                </label>
                <p className="text-xs text-zinc-500">
                  Le rapport de relecture va à l&apos;IA qui a écrit la leçon : elle applique les remarques
                  qu&apos;elle juge justes, puis la leçon est relue à nouveau, jusqu&apos;à ce nombre de fois.
                  0 : relecture seule.
                </p>
              </>
            )}
            {result && (
              <p role="status" className={`text-sm ${result.ok ? "text-emerald-600" : "text-red-600"}`}>
                {result.ok ? "✅" : "❌"} {result.message}
              </p>
            )}
            {settings.errors[name] && (
              <p className="text-sm text-red-600">
                ⚠️ Inutilisable pour l&apos;instant : {settings.errors[name]}
              </p>
            )}
            {settings.active[name] && (
              <p className="text-xs text-zinc-500">Utilisée maintenant : {settings.active[name]}</p>
            )}
          </fieldset>
        );
      })}
      <fieldset className="grid gap-2 rounded-lg border border-zinc-200 p-3 dark:border-zinc-800">
        <legend className="px-1 font-medium">Génération</legend>
        <label className="flex flex-wrap items-center gap-2 text-sm" htmlFor="generation-unit">
          Quand une leçon pas encore écrite est demandée, écrire
          <select
            id="generation-unit"
            value={draft.generationUnit}
            onChange={(e) => setDraft((d) => ({ ...d, generationUnit: e.target.value as GenerationUnit }))}
            className={input}
          >
            {GENERATION_UNITS.map((unit) => (
              <option key={unit.value} value={unit.value}>
                {unit.label}
              </option>
            ))}
          </select>
        </label>
        <p className="text-xs text-zinc-500">
          La leçon demandée est écrite en premier, puis le reste de sa section ou de son niveau. « Générer ce
          niveau » et « Tout générer » restent disponibles sur la page du cours.
        </p>
      </fieldset>
      <button type="submit" disabled={busy || !changed} className="w-fit btn btn-sm">
        Enregistrer les rôles
      </button>
    </form>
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
    <details
      open={!connection || !connection.complete}
      className="rounded-lg border border-zinc-200 p-3 dark:border-zinc-800"
    >
      <summary className="flex cursor-pointer flex-wrap items-baseline justify-between gap-2">
        <span className="font-medium">
          {name}
          {connection && (
            <span className="ml-2 font-mono text-sm font-normal text-zinc-500">{connection.model}</span>
          )}
        </span>
        <span className="text-sm text-zinc-500">
          {!connection
            ? "à configurer"
            : connection.complete
              ? `✅ configuré${connection.secret_hint ? ` (…${connection.secret_hint})` : ""}`
              : "⚠️ à compléter"}
        </span>
      </summary>
      <form onSubmit={submit} className="mt-3 grid gap-2" aria-label={name}>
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
        <label className="grid gap-1 text-sm" htmlFor={`${id}-label`}>
          Nom (facultatif, pour la reconnaître)
          <input
            id={`${id}-label`}
            maxLength={100}
            placeholder={`ex. ${kind.label} perso`}
            value={label}
            disabled={disabled}
            onChange={(e) => setLabel(e.target.value)}
            className={input}
          />
        </label>
        {gpu ? (
          <GpuProviderFields
            model={model}
            options={gpuOptions}
            disabled={disabled}
            onModel={setModel}
            onOptions={setGpuOptions}
          />
        ) : (
          <label className="grid gap-1 text-sm" htmlFor={`${id}-model`}>
            Modèle par défaut
            <ModelPicker
              id={`${id}-model`}
              known={kind.models}
              connectionId={connection?.id}
              placeholder={kind.name === "ollama" ? "ex. qwen3" : "nom du modèle"}
              value={model}
              disabled={disabled}
              onChange={setModel}
              className={`${input} font-mono`}
            />
          </label>
        )}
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
              className={`${input} font-mono`}
            />
          </label>
        )}
        <div className="flex flex-wrap items-center gap-2">
          <button type="submit" disabled={disabled || busy || !ready} className="btn btn-sm">
            Enregistrer
          </button>
          {connection && (
            <button type="button" disabled={busy} onClick={runTest} className={secondaryButton}>
              Tester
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
              className={secondaryButton}
            >
              Supprimer
            </button>
          )}
          {onCancel && (
            <button type="button" disabled={busy} onClick={onCancel} className={secondaryButton}>
              Annuler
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
        </div>
        {test && (
          <p role="status" className={`text-sm ${test.ok ? "text-emerald-600" : "text-red-600"}`}>
            {test.ok ? "✅" : "❌"} {test.message}
          </p>
        )}
      </form>
      {gpu && connection && <GpuSessionControls connection={connection} />}
    </details>
  );
}
