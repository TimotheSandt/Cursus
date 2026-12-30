"use client";

import { useState, type ReactNode } from "react";
import { TYPING_DELAY, useAutoSave } from "@/lib/autosave";
import {
  LEVEL_LABELS,
  MAX_REVIEW_ITERATIONS,
  type AIOptionsInput,
  type AppSettings,
  type GenerationUnit,
  type Level,
  type ReviewScope,
} from "@/lib/api";
import {
  GENERATION_UNITS,
  LEVEL_ORDER,
  optionsDraft,
  optionsInput,
  orderedRange,
  REVIEW_SCOPES,
  type OptionsDraft,
} from "@/lib/aiRoles";
import { SaveStatusLine } from "./SaveStatusLine";

/** Champ sans largeur imposée ; `field` : pleine largeur. */
export const fieldBase =
  "min-w-0 rounded-lg border border-zinc-300 bg-white px-3 py-1.5 text-sm dark:border-zinc-700 dark:bg-zinc-900";
export const field = `${fieldBase} w-full`;
export const secondaryButton =
  "rounded-lg border border-zinc-300 px-3 py-1.5 text-sm hover:bg-zinc-100 disabled:opacity-50 dark:border-zinc-700 dark:hover:bg-zinc-800";

const BOX = {
  light: {
    icon: "🪶",
    title: "IA économique",
    role: "économique",
    help: "Ce que l'IA principale lui confie. Le plan et l'examen restent à la principale.",
  },
  review: {
    icon: "🔎",
    title: "Relecture",
    role: "revue",
    help: "Quand et comment l'IA de revue relit ce qui est écrit.",
  },
};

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

/**
 * Réglages propres à l'IA économique, à la revue et à la génération (les IA se choisissent dans
 * la liste, voir AIList). Tout s'enregistre de soi-même : un choix tout de suite, un champ tapé
 * après une courte pause.
 */
export function RolesForm({
  settings,
  onSave,
}: {
  settings: AppSettings;
  onSave: (options: AIOptionsInput) => Promise<boolean>;
}) {
  const [draft, setDraft] = useState<OptionsDraft>(() => optionsDraft(settings));
  const saver = useAutoSave(onSave);
  const levels = Object.keys(LEVEL_LABELS) as Level[];

  /** Change le brouillon et l'enregistre (après `delay` ms pour un champ tapé). */
  const update = (patch: Partial<OptionsDraft>, delay = 0) => {
    const next = { ...draft, ...patch };
    setDraft(next);
    saver.schedule(optionsInput(next), delay);
  };

  const options = (name: "light" | "review") => {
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
            Lire tout un niveau (ou tout le cours, ou toute une section) permet de juger aussi la progression
            : répétitions, notion utilisée avant d&apos;être expliquée, test sur ce qui n&apos;a pas été vu.
            La relecture ne part qu&apos;une fois tout ce contenu écrit. Le rapport va à l&apos;IA qui a écrit
            : elle applique les remarques qu&apos;elle juge justes, puis c&apos;est relu à nouveau,
            jusqu&apos;au nombre d&apos;allers-retours choisi. 0 : relecture seule.
          </p>
        </details>
      </>
    );
  };

  return (
    <div className="grid gap-4">
      <SaveStatusLine status={saver.status} />
      <div className="grid gap-4 md:grid-cols-2">
        {(["light", "review"] as const).map((name) => (
          <AIBox key={name} icon={BOX[name].icon} title={BOX[name].title} help={BOX[name].help}>
            {settings.roles[name] ? (
              options(name)
            ) : (
              <p className="text-sm text-zinc-500">
                Aucune pour l&apos;instant : coche « {BOX[name].role} » sur une IA de la liste.
              </p>
            )}
          </AIBox>
        ))}
        <div className="grid md:col-span-2">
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
        </div>
      </div>
    </div>
  );
}
