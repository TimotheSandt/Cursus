"use client";

import { useRef, useState, type ReactNode } from "react";
import { TYPING_DELAY, useAutoSave } from "@/lib/autosave";
import { ASSISTANT_USES, aiLabel, usesDraft, usesInput } from "@/lib/assistantAI";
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
  type UsesInput,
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
import { combined, SaveStatusLine } from "./SaveStatusLine";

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

function StatusPill({ status }: { status: RoleStatus }) {
  return (
    <p
      role="status"
      className={`flex items-start gap-2 rounded-lg border px-3 py-1.5 text-xs ${TONE[status.tone]}`}
    >
      <span aria-hidden>{TONE_ICON[status.tone]}</span>
      <span className="min-w-0 break-words">
        {status.tone === "ok" ? "Utilisée maintenant : " : ""}
        {status.text}
      </span>
    </p>
  );
}

/**
 * Choix des IA, une case par rôle et par assistant dans la même grille, et réglages de
 * génération. Tout s'enregistre de soi-même : un choix tout de suite, un champ tapé après une
 * courte pause.
 */
export function RolesForm({
  settings,
  onSave,
  onSaveUses,
}: {
  settings: AppSettings;
  onSave: (roles: RolesInput) => Promise<boolean>;
  onSaveUses: (uses: UsesInput) => Promise<boolean>;
}) {
  const [draft, setDraft] = useState<RolesDraft>(() => draftFrom(settings));
  const [uses, setUses] = useState(() => usesDraft(settings));
  const rolesSaver = useAutoSave(onSave);
  const usesSaver = useAutoSave(onSaveUses);
  const [test, setTest] = useState<Partial<Record<AIRoleName, ConnectionTest>>>({});
  const [testing, setTesting] = useState<AIRoleName[]>([]);
  const testRun = useRef<Record<AIRoleName, number>>({ main: 0, light: 0, review: 0 });
  const levels = Object.keys(LEVEL_LABELS) as Level[];

  /** Change le brouillon et l'enregistre (après `delay` ms pour un champ tapé). */
  const update = (patch: Partial<RolesDraft>, delay = 0) => {
    const next = { ...draft, ...patch };
    setDraft(next);
    rolesSaver.schedule(rolesInput(next), delay);
  };

  // Un résultat de test ne vaut que pour la connexion et le modèle testés.
  const setRole = (name: AIRoleName, value: Partial<RoleDraft>, delay = 0) => {
    update({ [name]: { ...draft[name], ...value } }, delay);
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
                update({ lightMinLevel: min, lightMaxLevel: max });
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
              onChange={(e) => update({ lightMaxLevel: e.target.value as Level })}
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
              onChange={(e) => update({ lightAuto: e.target.checked })}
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
              onChange={(e) => update({ reviewAuto: e.target.checked })}
              className="mt-1 accent-indigo-600"
            />
            Relire dès que c&apos;est écrit (sinon : bouton « Faire relire » dans la leçon)
          </label>
          <label className="grid gap-1 text-sm" htmlFor="role-review-scope">
            Lit d&apos;un coup
            <select
              id="role-review-scope"
              value={draft.reviewScope}
              onChange={(e) => update({ reviewScope: e.target.value as ReviewScope })}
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
                update(
                  {
                    reviewIterations: Math.min(
                      MAX_REVIEW_ITERATIONS,
                      Math.max(0, Math.trunc(Number(e.target.value) || 0)),
                    ),
                  },
                  TYPING_DELAY,
                )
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
    <div className="grid gap-4">
      <SaveStatusLine status={combined(rolesSaver.status, usesSaver.status)} />
      <div className="grid gap-4 md:grid-cols-2">
        {ROLE_NAMES.map((name) => {
          const text = ROLE_TEXT[name];
          const role = draft[name];
          const conn = settings.connections.find((c) => String(c.id) === role.connection);
          const result = test[name];
          const extra = conn ? options(name) : null;
          return (
            <AIBox
              key={name}
              icon={text.icon}
              title={text.title}
              badge={text.optional ? "facultative" : undefined}
              help={text.help}
              status={<StatusPill status={roleStatus(settings, name)} />}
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
                    onChange={(model) => setRole(name, { model }, TYPING_DELAY)}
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
              onChange={(e) => update({ generationUnit: e.target.value as GenerationUnit })}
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
        {ASSISTANT_USES.map(({ use, icon, label, hint, inherit }) => {
          // Choix enregistré qui n'est plus dans la liste des IA de secours.
          const lost = Boolean(settings.uses[use]) && usesDraft(settings)[use] === "";
          return (
            <AIBox key={use} icon={icon} title={label} help={hint}>
              <label className="grid gap-1 text-sm font-medium" htmlFor={`use-${use}`}>
                IA par défaut
                <select
                  id={`use-${use}`}
                  className={`${field} font-normal`}
                  value={uses[use]}
                  onChange={(e) => {
                    const next = { ...uses, [use]: e.target.value };
                    setUses(next);
                    usesSaver.schedule(usesInput(settings.fallbacks, next));
                  }}
                >
                  <option value="">Comme {inherit}</option>
                  {settings.fallbacks.map((f, i) => (
                    <option key={`${f.connection_id}:${f.model}`} value={`${f.connection_id}:${f.model}`}>
                      {i + 1}. {aiLabel(f, settings)}
                    </option>
                  ))}
                </select>
              </label>
              <p className="text-xs text-zinc-500">
                Choisie dans ta liste d&apos;IA de secours, plus bas. Tu peux en changer pendant la
                discussion.
              </p>
              {lost && (
                <p className="text-xs text-amber-600">
                  L&apos;IA choisie n&apos;est plus dans ta liste d&apos;IA de secours : {inherit} la
                  remplace.
                </p>
              )}
            </AIBox>
          );
        })}
      </div>
    </div>
  );
}
