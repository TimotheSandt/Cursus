"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import {
  api,
  LEVEL_LABELS,
  MAX_REVIEW_ITERATIONS,
  type AIRoleName,
  type AppSettings,
  type Level,
} from "@/lib/api";
import {
  connectionName,
  GENERATION_UNITS,
  LEVEL_ORDER,
  REVIEW_SCOPES,
  ROLE_NAMES,
  type CourseAIDraft,
  type RoleDraft,
} from "@/lib/aiRoles";
import { useResource } from "@/lib/useResource";
import { ErrorBox } from "./ErrorBox";
import { ModelPicker } from "./ModelPicker";

const field = "rounded-lg border-2 border-zinc-300 bg-transparent px-2 py-1 dark:border-zinc-700";

const ROLE_LABELS: Record<AIRoleName, string> = {
  main: "IA principale (plan, examens, leçons difficiles)",
  light: "IA économique (leçons simples)",
  review: "IA de revue",
};

type Props = {
  draft: CourseAIDraft;
  onChange: (draft: CourseAIDraft) => void;
  disabled: boolean;
};

/** « Paramètres avancés » du formulaire de création : remplacent les Réglages pour ce cours. */
export function CourseAIAdvanced(props: Props) {
  const [open, setOpen] = useState(false);
  return (
    <details
      className="rounded-lg border border-zinc-200 p-3 text-sm dark:border-zinc-800"
      onToggle={(e) => setOpen(e.currentTarget.open)}
    >
      <summary className="cursor-pointer font-medium">⚙️ Paramètres avancés (IA de ce cours)</summary>
      {open && <AdvancedFields {...props} />}
    </details>
  );
}

function AdvancedFields({ draft, onChange, disabled }: Props) {
  const { data: settings, error, reload } = useResource(useCallback(() => api.getSettings(), []));
  if (error) return <ErrorBox message={error} onRetry={reload} />;
  if (!settings) return <p className="mt-2 text-zinc-500">Chargement…</p>;

  const set = (patch: Partial<CourseAIDraft>) => onChange({ ...draft, ...patch });
  const setRole = (name: AIRoleName, patch: Partial<RoleDraft>) =>
    set({ [name]: { ...draft[name], ...patch } } as Partial<CourseAIDraft>);
  const fromSettings = (value: string) => `comme dans Réglages (${value})`;
  const accountLevels = `${LEVEL_LABELS[settings.light_min_level]} → ${LEVEL_LABELS[settings.light_max_level]}`;
  const lightOff = draft.light.connection === "off";
  const reviewOff = draft.review.connection === "off";
  const minIndex = draft.lightMinLevel ? LEVEL_ORDER.indexOf(draft.lightMinLevel) : 0;

  return (
    <div className="mt-3 grid gap-3">
      <p className="text-zinc-500">
        Ces choix ne valent que pour ce cours. Les connexions se gèrent dans{" "}
        <Link href="/settings" className="text-indigo-600 hover:underline">
          Réglages
        </Link>
        .
      </p>
      {ROLE_NAMES.map((name) => (
        <div key={name} className="flex flex-wrap items-end gap-2">
          <label className="grid gap-1" htmlFor={`course-ai-${name}`}>
            {ROLE_LABELS[name]}
            <select
              id={`course-ai-${name}`}
              value={draft[name].connection}
              disabled={disabled}
              onChange={(e) => setRole(name, { connection: e.target.value })}
              className={field}
            >
              <option value="">{fromSettings(settings.active[name] ?? "aucune")}</option>
              {name !== "main" && <option value="off">aucune pour ce cours</option>}
              {settings.connections
                .filter((c) => c.complete)
                .map((c) => (
                  <option key={c.id} value={c.id}>
                    {connectionName(c, settings)}
                  </option>
                ))}
            </select>
          </label>
          {draft[name].connection !== "" && draft[name].connection !== "off" && (
            <label className="grid gap-1" htmlFor={`course-ai-${name}-model`}>
              Modèle (vide : celui de la connexion)
              <ModelPicker
                key={draft[name].connection}
                id={`course-ai-${name}-model`}
                known={knownModels(settings, draft[name].connection)}
                connectionId={Number(draft[name].connection)}
                disabled={disabled}
                placeholder={modelOf(settings, draft[name].connection)}
                value={draft[name].model}
                onChange={(model) => setRole(name, { model })}
                className={`${field} font-mono`}
              />
            </label>
          )}
        </div>
      ))}

      {!lightOff && (
        <fieldset className="grid gap-2">
          <legend className="mb-1 text-zinc-600 dark:text-zinc-400">IA économique</legend>
          <div className="flex flex-wrap items-center gap-2">
            <label htmlFor="course-light-min">Niveaux de</label>
            <select
              id="course-light-min"
              value={draft.lightMinLevel}
              disabled={disabled}
              onChange={(e) => {
                const min = e.target.value as Level | "";
                const max =
                  min &&
                  draft.lightMaxLevel &&
                  LEVEL_ORDER.indexOf(draft.lightMaxLevel) < LEVEL_ORDER.indexOf(min)
                    ? min
                    : draft.lightMaxLevel;
                set({ lightMinLevel: min, lightMaxLevel: max });
              }}
              className={field}
            >
              <option value="">{fromSettings(accountLevels)}</option>
              {LEVEL_ORDER.map((level) => (
                <option key={level} value={level}>
                  {LEVEL_LABELS[level]}
                </option>
              ))}
            </select>
            <label htmlFor="course-light-max">à</label>
            <select
              id="course-light-max"
              value={draft.lightMaxLevel}
              disabled={disabled}
              onChange={(e) => set({ lightMaxLevel: e.target.value as Level | "" })}
              className={field}
            >
              <option value="">comme dans Réglages</option>
              {LEVEL_ORDER.filter((level) => LEVEL_ORDER.indexOf(level) >= minIndex).map((level) => (
                <option key={level} value={level}>
                  {LEVEL_LABELS[level]}
                </option>
              ))}
            </select>
          </div>
          <label className="flex flex-wrap items-center gap-2" htmlFor="course-light-auto">
            L&apos;IA principale peut lui confier des modules plus avancés jugés simples (jamais
            l&apos;expert)
            <select
              id="course-light-auto"
              value={draft.lightAuto}
              disabled={disabled}
              onChange={(e) => set({ lightAuto: e.target.value as CourseAIDraft["lightAuto"] })}
              className={field}
            >
              <option value="">{fromSettings(settings.light_auto ? "oui" : "non")}</option>
              <option value="oui">oui</option>
              <option value="non">non</option>
            </select>
          </label>
        </fieldset>
      )}

      {!reviewOff && (
        <fieldset className="grid gap-2">
          <legend className="mb-1 text-zinc-600 dark:text-zinc-400">Relecture</legend>
          <label className="flex flex-wrap items-center gap-2" htmlFor="course-review-auto">
            Relire le contenu dès qu&apos;il est écrit
            <select
              id="course-review-auto"
              value={draft.reviewAuto}
              disabled={disabled}
              onChange={(e) => set({ reviewAuto: e.target.value as CourseAIDraft["reviewAuto"] })}
              className={field}
            >
              <option value="">{fromSettings(settings.review_auto ? "oui" : "non")}</option>
              <option value="oui">oui</option>
              <option value="non">non</option>
            </select>
          </label>
          <label className="flex flex-wrap items-center gap-2" htmlFor="course-review-iterations">
            Nombre d&apos;allers-retours max avec l&apos;IA qui a écrit la leçon
            <input
              id="course-review-iterations"
              type="number"
              min={0}
              max={MAX_REVIEW_ITERATIONS}
              disabled={disabled}
              placeholder={String(settings.review_iterations)}
              value={draft.reviewIterations}
              onChange={(e) => {
                const raw = e.target.value;
                const value =
                  raw === ""
                    ? ""
                    : String(Math.min(MAX_REVIEW_ITERATIONS, Math.max(0, Math.trunc(Number(raw)) || 0)));
                set({ reviewIterations: value });
              }}
              className={`${field} w-20`}
            />
          </label>
          <label className="flex flex-wrap items-center gap-2" htmlFor="course-review-scope">
            L&apos;IA de revue lit d&apos;un coup
            <select
              id="course-review-scope"
              value={draft.reviewScope}
              disabled={disabled}
              onChange={(e) => set({ reviewScope: e.target.value as CourseAIDraft["reviewScope"] })}
              className={field}
            >
              <option value="">
                {fromSettings(REVIEW_SCOPES.find((s) => s.value === settings.review_scope)?.label ?? "")}
              </option>
              {REVIEW_SCOPES.map((scope) => (
                <option key={scope.value} value={scope.value}>
                  {scope.label}
                </option>
              ))}
            </select>
          </label>
        </fieldset>
      )}

      <fieldset className="grid gap-2">
        <legend className="mb-1 text-zinc-600 dark:text-zinc-400">Génération</legend>
        <label className="flex flex-wrap items-center gap-2" htmlFor="course-generation-unit">
          Quand une leçon pas encore écrite est demandée, écrire
          <select
            id="course-generation-unit"
            value={draft.generationUnit}
            disabled={disabled}
            onChange={(e) => set({ generationUnit: e.target.value as CourseAIDraft["generationUnit"] })}
            className={field}
          >
            <option value="">
              {fromSettings(GENERATION_UNITS.find((u) => u.value === settings.generation_unit)?.label ?? "")}
            </option>
            {GENERATION_UNITS.map((unit) => (
              <option key={unit.value} value={unit.value}>
                {unit.label}
              </option>
            ))}
          </select>
        </label>
      </fieldset>
    </div>
  );
}

function knownModels(settings: AppSettings, connection: string): string[] {
  const kind = settings.connections.find((c) => String(c.id) === connection)?.kind;
  return settings.kinds.find((k) => k.name === kind)?.models ?? [];
}

function modelOf(settings: AppSettings, connection: string): string {
  return settings.connections.find((c) => String(c.id) === connection)?.model ?? "";
}
