"use client";

import Link from "next/link";
import { useCallback } from "react";
import { api, type CostEstimatePart, type CourseFormat, type Level } from "@/lib/api";
import { countUnits, isChapters } from "@/lib/courseFormat";
import { basisLabel, formatCo2, formatTokens, formatUsd, ROLE_LABELS } from "@/lib/costs";
import { useResource } from "@/lib/useResource";

type Props = {
  format?: CourseFormat;
  level: Level;
  levelEnd: Level;
  generateAll: boolean;
  usePapers: boolean;
};

function amount(part: CostEstimatePart): string {
  const parts = [`≈ ${formatUsd(part.cost_usd)}`];
  if (part.included_usd > 0) parts.push(`+ ${formatUsd(part.included_usd)} inclus dans l'abonnement`);
  return parts.join(" ");
}

/** Estimation du prix en jetons d'IA du cours, avant de le créer. */
export function CostEstimateBox({ format = "parcours", level, levelEnd, generateAll, usePapers }: Props) {
  const { data, error } = useResource(
    useCallback(
      () => api.estimateCourse({ format, level, levelEnd, generateAll, usePapers }),
      [format, level, levelEnd, generateAll, usePapers],
    ),
  );
  // Sans IA configurée (503), rien à estimer : le formulaire le dira à la création.
  if (error || !data) return null;
  const unpriced = data.full.unpriced_models;
  // Un cours n'écrit rien à l'avance : seuls les plans se paient à la création.
  const whole = generateAll || isChapters(format);
  return (
    <details className="rounded-lg border border-zinc-200 p-3 text-sm dark:border-zinc-800">
      <summary className="cursor-pointer">
        💰 Coût estimé en jetons d&apos;IA : <strong>{amount(data.now)}</strong>
        {generateAll ? " pour tout le cours" : " maintenant (plans)"}
        {!whole && <> · cours complet {amount(data.full)}</>}
        {isChapters(format) && " · puis les séances avec l'assistant, au fil des révisions"}
        <span className="block text-xs text-zinc-500">
          🌱 Impact carbone estimé : ≈ {formatCo2(data.now.co2_g)}
          {!whole && <> maintenant, ≈ {formatCo2(data.full.co2_g)} pour le cours complet</>}
        </span>
      </summary>
      <div className="mt-2 grid gap-2 text-zinc-600 dark:text-zinc-400">
        {isChapters(format) ? (
          <p>
            Estimation {basisLabel(data.basis)} : le découpage du cours et le plan de{" "}
            {countUnits(format, data.levels)} (nombre supposé : l&apos;IA en choisit 2 à 5). Rien n&apos;est
            écrit à l&apos;avance ; chaque séance avec l&apos;assistant coûte ensuite selon sa longueur.
          </p>
        ) : (
          <p>
            Estimation {basisLabel(data.basis)}, pour {countUnits(format, data.levels)} d&apos;environ{" "}
            {Math.round(data.steps_per_level.lesson ?? 0)} leçons,{" "}
            {Math.round(data.steps_per_level.test ?? 0)} tests, un résumé express et un examen chacun. Le vrai
            coût dépend de la longueur des réponses de l&apos;IA, et monte si le parcours se sépare en
            plusieurs chemins (plus de niveaux à écrire).
          </p>
        )}
        <table className="w-full text-left">
          <thead>
            <tr className="text-xs text-zinc-500">
              <th className="font-normal">IA</th>
              <th className="font-normal">Appels</th>
              <th className="font-normal">Jetons (lus / écrits)</th>
              <th className="font-normal">Coût</th>
              <th className="font-normal">CO₂e (estim.)</th>
            </tr>
          </thead>
          <tbody>
            {data.full.lines.map((line) => (
              <tr key={line.role}>
                <td>
                  {ROLE_LABELS[line.role]} <span className="text-zinc-500">({line.label})</span>
                </td>
                <td>{line.calls}</td>
                <td>
                  {formatTokens(line.input_tokens)} / {formatTokens(line.output_tokens)}
                </td>
                <td>
                  {line.cost_usd === null
                    ? "tarif inconnu"
                    : `${formatUsd(line.cost_usd)}${line.included ? " (abonnement)" : ""}`}
                </td>
                <td>{formatCo2(line.co2_g)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="text-xs text-zinc-500">
          Détail pour le cours complet. Tarifs du {data.prices_date}. Le CO₂ est un ordre de grandeur calculé
          à partir des jetons et de la taille du modèle (
          <Link href="/couts#carbone" className="text-indigo-600 hover:underline">
            méthode et sources
          </Link>
          ).
        </p>
        {unpriced.length > 0 && (
          <p className="text-amber-700 dark:text-amber-400">
            Pas de tarif connu pour {unpriced.join(", ")} :{" "}
            <Link href="/couts#tarifs" className="text-indigo-600 hover:underline">
              indiquer son prix
            </Link>
            .
          </p>
        )}
      </div>
    </details>
  );
}
