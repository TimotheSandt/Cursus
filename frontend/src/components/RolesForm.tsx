"use client";

import { useRef, useState, type ReactNode } from "react";
import {
  api,
  LEVEL_LABELS,
  MAX_REVIEW_ITERATIONS,
  type AIRoleName,
  type AppSettings,
  type ConnectionTest,
  type GenerationUnit,
  type Level,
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
  roleStatus,
  rolesInput,
  type RoleDraft,
  type RolesDraft,
  type RoleStatus,
} from "@/lib/aiRoles";
import { ModelPicker } from "./ModelPicker";

/** Champ sans largeur imposée ; `field` : pleine largeur. */
export const fieldBase =
  "min-w-0 rounded-lg border border-zinc-300 bg-white px-3 py-1.5 text-sm dark:border-zinc-700 dark:bg-zinc-900";
export const field = `${fieldBase} w-full`;
export const secondaryButton =
  "rounded-lg border border-zinc-300 px-3 py-1.5 text-sm hover:bg-zinc-100 disabled:opacity-50 dark:border-zinc-700 dark:hover:bg-zinc-800";

const ROLE_TEXT: Record<
  AIRoleName,
  { icon: string; title: string; optional: boolean; help: string; none: string }
> = {
  main: {
    icon: "🧠",
    title: "IA principale",
    optional: false,
    help: "Écrit le plan du cours, l'examen final et les leçons qui ne vont pas à l'IA économique. Répond aussi dans le tuteur.",
    none: "Automatique (première connexion prête)",
  },
  light: {
    icon: "🪶",
    title: "IA économique",
    optional: true,
    help: "Écrit les leçons et tests des modules simples, pour dépenser moins. Le plan et l'examen restent à l'IA principale.",
    none: "Aucune (tout par l'IA principale)",
  },
  review: {
    icon: "🔎",
    title: "IA de revue",
    optional: true,
    help: "Relit les leçons : signale les erreurs et ce qui gêne l'apprentissage, propose des améliorations et des idées d'exercices.",
    none: "Aucune (pas de relecture)",
  },
};

const TONE: Record<RoleStatus["tone"], string> = {
  ok: "border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950 dark:text-emerald-300",
  off: "border-zinc-200 bg-zinc-50 text-zinc-600 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-400",
  error: "border-red-200 bg-red-50 text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-300",
};
const TONE_ICON: Record<RoleStatus["tone"], string> = { ok: "●", off: "○", error: "⚠️" };

/** Case d'un réglage d'IA : pictogramme, titre, explication, champs, état en bas. */
export function AIBox({
  icon,
  title,
  badge,
  help,
  status,
  children,
}: {
  icon: string;
  title: string;
  badge?: string;
  help: string;
  status?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section
      aria-label={title}
      className="flex min-w-0 flex-col gap-3 rounded-2xl border border-zinc-200 bg-[var(--card)] p-4 sm:p-5 dark:border-zinc-800"
    >
      <header className="flex items-start gap-3">
        <span
          aria-hidden
          className="grid size-11 shrink-0 place-items-center rounded-xl bg-zinc-100 text-2xl dark:bg-zinc-800"
        >
          {icon}
        </span>
        <span className="grid min-w-0 gap-0.5">
          <span className="flex flex-wrap items-center gap-2">
            <h3 className="font-display text-lg font-bold text-[var(--heading)]">{title}</h3>
            {badge && <span className="tag">{badge}</span>}
          </span>
          <span className="text-sm text-zinc-500">{help}</span>
        </span>
      </header>
      {children}
      {status && <div className="mt-auto pt-1">{status}</div>}
    </section>
  );
}

function StatusPill({ status, pending }: { status: RoleStatus; pending: boolean }) {
  return (
    <p
      role="status"
      className={`flex items-start gap-2 rounded-lg border px-3 py-1.5 text-xs ${TONE[status.tone]}`}
    >
      <span aria-hidden>{TONE_ICON[status.tone]}</span>
      <span className="min-w-0 break-words">
        {status.tone === "ok" ? "Utilisée maintenant : " : ""}
        {status.text}
        {pending && <span className="block opacity-80">Changement pas encore enregistré.</span>}
      </span>
    </p>
  );
}

/** Choix des IA par rôle (une case par rôle, en grille) et réglages de génération. */
export function RolesForm({
  settings,
  onSave,
}: {
  settings: AppSettings;
  onSave: (roles: RolesInput) => Promise<boolean>;
}) {
  const saved = draftFrom(settings);
  const [draft, setDraft] = useState<RolesDraft>(saved);
  const [busy, setBusy] = useState(false);
  const [test, setTest] = useState<Partial<Record<AIRoleName, ConnectionTest>>>({});
  const [testing, setTesting] = useState<AIRoleName[]>([]);
  const testRun = useRef<Record<AIRoleName, number>>({ main: 0, light: 0, review: 0 });
  const changed = JSON.stringify(rolesInput(draft)) !== JSON.stringify(rolesInput(saved));
  const levels = Object.keys(LEVEL_LABELS) as Level[];

  // Un résultat de test ne vaut que pour la connexion et le modèle testés.
  const setRole = (name: AIRoleName, value: Partial<RoleDraft>) => {
    setDraft((d) => ({ ...d, [name]: { ...d[name], ...value } }));
    testRun.current[name] += 1;
    setTest((t) => ({ ...t, [name]: undefined }));
  };

  const runTest = async (name: AIRoleName) => {
    const { connection, model } = draft[name];
    if (!connection) return;
    const run = ++testRun.current[name];
    setTest((t) => ({ ...t, [name]: { ok: true, message: "Test en cours…" } }));
    setTesting((t) => [...t, name]);
    let result: ConnectionTest;
    try {
      result = await api.testConnection(Number(connection), model.trim() || undefined);
    } catch (e) {
      result = { ok: false, message: e instanceof Error ? e.message : String(e) };
    }
    setTesting((t) => t.filter((n) => n !== name));
    // Ignoré si la connexion ou le modèle a changé pendant le test.
    if (run === testRun.current[name]) setTest((t) => ({ ...t, [name]: result }));
  };

  /** Revient aux choix enregistrés ; les tests en cours ou passés ne valent plus. */
  const cancel = () => {
    for (const name of ROLE_NAMES) testRun.current[name] += 1;
    setTest({});
    setDraft(saved);
  };

  const options = (name: AIRoleName) => {
    if (name === "light")
      return (
        <>
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <label htmlFor="role-light-min">Niveaux confiés : de</label>
            <select
              id="role-light-min"
              value={draft.lightMinLevel}
              onChange={(e) => {
                const [min, max] = orderedRange(e.target.value as Level, draft.lightMaxLevel);
                setDraft((d) => ({ ...d, lightMinLevel: min, lightMaxLevel: max }));
              }}
              className={fieldBase}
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
              className={fieldBase}
            >
              {levels
                .filter((level) => LEVEL_ORDER.indexOf(level) >= LEVEL_ORDER.indexOf(draft.lightMinLevel))
                .map((level) => (
                  <option key={level} value={level}>
                    {LEVEL_LABELS[level]}
                  </option>
                ))}
            </select>
          </div>
          <label className="flex items-start gap-2 text-sm">
            <input
              type="checkbox"
              checked={draft.lightAuto}
              onChange={(e) => setDraft((d) => ({ ...d, lightAuto: e.target.checked }))}
              className="mt-1 accent-indigo-600"
            />
            L&apos;IA principale peut aussi lui confier des modules plus avancés qu&apos;elle juge simples
            (jamais le niveau expert)
          </label>
        </>
      );
    if (name === "review")
      return (
        <>
          <label className="flex items-start gap-2 text-sm">
            <input
              type="checkbox"
              checked={draft.reviewAuto}
              onChange={(e) => setDraft((d) => ({ ...d, reviewAuto: e.target.checked }))}
              className="mt-1 accent-indigo-600"
            />
            Relire dès que c&apos;est écrit (sinon : bouton « Faire relire » dans la leçon)
          </label>
          <label className="grid gap-1 text-sm" htmlFor="role-review-scope">
            Lit d&apos;un coup
            <select
              id="role-review-scope"
              value={draft.reviewScope}
              onChange={(e) => setDraft((d) => ({ ...d, reviewScope: e.target.value as ReviewScope }))}
              className={field}
            >
              {REVIEW_SCOPES.map((scope) => (
                <option key={scope.value} value={scope.value}>
                  {scope.label}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-wrap items-center gap-2 text-sm" htmlFor="role-review-iterations">
            Allers-retours max avec l&apos;IA qui a écrit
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
              className={`${fieldBase} w-20`}
            />
          </label>
          <details className="text-xs text-zinc-500">
            <summary className="cursor-pointer">Comment marche la relecture ?</summary>
            <p className="mt-1">
              Lire tout un niveau (ou tout le cours, ou toute une section) permet de juger aussi la
              progression : répétitions, notion utilisée avant d&apos;être expliquée, test sur ce qui n&apos;a
              pas été vu. La relecture ne part qu&apos;une fois tout ce contenu écrit. Le rapport va à
              l&apos;IA qui a écrit : elle applique les remarques qu&apos;elle juge justes, puis c&apos;est
              relu à nouveau, jusqu&apos;au nombre d&apos;allers-retours choisi. 0 : relecture seule.
            </p>
          </details>
        </>
      );
    return null;
  };

  return (
    <form
      className="grid gap-4"
      onSubmit={async (event) => {
        event.preventDefault();
        setBusy(true);
        await onSave(rolesInput(draft));
        setBusy(false);
      }}
    >
      <div className="grid gap-4 md:grid-cols-2">
        {ROLE_NAMES.map((name) => {
          const text = ROLE_TEXT[name];
          const role = draft[name];
          const conn = settings.connections.find((c) => String(c.id) === role.connection);
          const result = test[name];
          const pending = JSON.stringify(role) !== JSON.stringify(saved[name]);
          const extra = conn ? options(name) : null;
          return (
            <AIBox
              key={name}
              icon={text.icon}
              title={text.title}
              badge={text.optional ? "facultative" : undefined}
              help={text.help}
              status={<StatusPill status={roleStatus(settings, name)} pending={pending} />}
            >
              <label className="grid gap-1 text-sm font-medium" htmlFor={`role-${name}`}>
                Connexion
                <select
                  id={`role-${name}`}
                  value={role.connection}
                  onChange={(e) => setRole(name, { connection: e.target.value })}
                  className={`${field} font-normal`}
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
                <div className="grid gap-1 text-sm">
                  <label className="font-medium" htmlFor={`role-${name}-model`}>
                    Modèle <span className="font-normal text-zinc-500">(vide : celui de la connexion)</span>
                  </label>
                  <ModelPicker
                    key={conn.id}
                    id={`role-${name}-model`}
                    known={settings.kinds.find((k) => k.name === conn.kind)?.models ?? []}
                    connectionId={conn.id}
                    placeholder={conn.model}
                    value={role.model}
                    onChange={(model) => setRole(name, { model })}
                    className={`${fieldBase} min-w-40 flex-1 basis-48 font-mono`}
                    actions={
                      <button
                        type="button"
                        disabled={testing.includes(name)}
                        onClick={() => runTest(name)}
                        className={secondaryButton}
                      >
                        Tester
                      </button>
                    }
                  />
                  {result && (
                    <p role="status" className={`text-sm ${result.ok ? "text-emerald-600" : "text-red-600"}`}>
                      {result.ok ? "✅" : "❌"} {result.message}
                    </p>
                  )}
                </div>
              )}
              {extra && (
                <div className="grid gap-2 border-t border-dashed border-zinc-200 pt-3 dark:border-zinc-800">
                  {extra}
                </div>
              )}
            </AIBox>
          );
        })}
        <AIBox
          icon="⚙️"
          title="Génération"
          help="Combien l'IA écrit d'un coup quand tu ouvres une leçon pas encore écrite."
        >
          <label className="grid gap-1 text-sm font-medium" htmlFor="generation-unit">
            Écrire
            <select
              id="generation-unit"
              value={draft.generationUnit}
              onChange={(e) => setDraft((d) => ({ ...d, generationUnit: e.target.value as GenerationUnit }))}
              className={`${field} font-normal`}
            >
              {GENERATION_UNITS.map((unit) => (
                <option key={unit.value} value={unit.value}>
                  {unit.label}
                </option>
              ))}
            </select>
          </label>
          <p className="text-xs text-zinc-500">
            La leçon demandée est écrite en premier, puis le reste de sa section ou de son niveau. « Générer
            ce niveau » et « Tout générer » restent disponibles sur la page du cours.
          </p>
        </AIBox>
      </div>
      <SaveBar
        changed={changed}
        busy={busy}
        onCancel={cancel}
        label="Enregistrer les rôles"
        savedText="Choix des IA enregistrés."
      />
    </form>
  );
}

/** Barre d'enregistrement : collée en bas de l'écran dès qu'il y a un changement. */
export function SaveBar({
  changed,
  busy,
  onCancel,
  label,
  savedText,
}: {
  changed: boolean;
  busy: boolean;
  onCancel: () => void;
  label: string;
  savedText: string;
}) {
  return (
    <div
      className={`flex flex-wrap items-center gap-3 rounded-xl border px-4 py-2.5 ${
        changed
          ? "sticky bottom-20 z-10 border-indigo-300 bg-[var(--card)] shadow-lg md:bottom-4 dark:border-indigo-800"
          : "border-transparent px-0"
      }`}
    >
      <span className="flex-1 text-sm text-zinc-500">
        {changed ? "Tu as des changements pas encore enregistrés." : savedText}
      </span>
      {changed && (
        <button type="button" disabled={busy} onClick={onCancel} className={secondaryButton}>
          Annuler
        </button>
      )}
      <button type="submit" disabled={busy || !changed} className="btn btn-sm">
        {label}
      </button>
    </div>
  );
}
