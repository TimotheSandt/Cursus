import Link from "next/link";
import type { ReactNode } from "react";
import { layoutPath, type NodeState } from "@/lib/path";

export type PathNode = {
  key: string | number;
  state: NodeState;
  /** Signe dans le nœud (✓, ▶, numéro…). */
  glyph: string;
  label: ReactNode;
  detail?: ReactNode;
  href?: string;
  /** Forme : rond (leçon), carré arrondi (test, examen), coffre (résumé express). */
  shape?: "round" | "test" | "chest";
  /** Titre affiché au-dessus du nœud (début d'un module, d'une branche…). */
  heading?: string;
  /** Lien d'action à côté du titre (« Réviser » un petit chapitre avec l'assistant). */
  headingAction?: { href: string; label: string };
  ariaLabel: string;
};

const STATE_CLASS: Record<NodeState, string> = {
  done: "node-done",
  now: "node-now",
  open: "node-open",
  lock: "node-lock",
};

const HEADING_SPACE = 44;

/**
 * Chemin visible du cours (maquette M05) : nœuds en zigzag reliés par une ligne ondulée, pleine
 * jusqu'à l'étape en cours puis en pointillés ondulés.
 */
export function PathView({
  nodes,
  label,
  compact = false,
}: {
  nodes: PathNode[];
  label: string;
  /** Colonne étroite (une branche) : zigzag plus serré, étapes plus espacées. */
  compact?: boolean;
}) {
  const layout = layoutPath(
    nodes.map((n) => n.state),
    {
      center: compact ? 40 : 80,
      amplitude: compact ? 12 : 44,
      step: compact ? 104 : 92,
      gaps: nodes.map((n, i) => (n.heading && i > 0 ? HEADING_SPACE : 0)),
    },
  );
  const top = nodes[0]?.heading ? HEADING_SPACE : 0;
  return (
    <div className="relative w-full" style={{ height: layout.height + top }}>
      <svg
        className="absolute top-0 left-0"
        width={layout.width}
        height={layout.height + top}
        viewBox={`0 ${-top} ${layout.width} ${layout.height + top}`}
        aria-hidden
      >
        {layout.segments.map((s, i) => (
          <path
            key={i}
            d={s.d}
            fill="none"
            strokeLinecap="round"
            style={{ stroke: s.walked ? "var(--ink-line)" : "var(--lock)" }}
            strokeWidth={s.walked ? 5 : 4}
            strokeDasharray={s.walked ? undefined : "2 12"}
          />
        ))}
      </svg>
      <ol aria-label={label}>
        {nodes.map((n, i) => {
          const p = layout.points[i];
          const size = n.state === "now" ? 64 : 56;
          const cls = `node ${STATE_CLASS[n.state]} ${n.shape === "test" ? "node-test" : ""} ${
            n.shape === "chest" && n.state !== "done" && n.state !== "now" ? "node-chest" : ""
          }`;
          const node = n.href ? (
            <Link href={n.href} className={cls} aria-label={n.ariaLabel}>
              {n.glyph}
            </Link>
          ) : (
            <span className={cls} role="img" aria-label={n.ariaLabel}>
              {n.glyph}
            </span>
          );
          return (
            <li
              key={n.key}
              data-state={n.state}
              className="absolute right-0 flex items-center gap-3"
              style={{ top: p.y + top - size / 2, left: p.x - size / 2 }}
            >
              {n.heading && (
                <p
                  className="eyebrow absolute -top-9 left-0 bg-[var(--paper)] pr-2 whitespace-nowrap"
                  style={{ left: -(p.x - size / 2) }}
                >
                  {n.heading}
                  {n.headingAction && (
                    <Link
                      href={n.headingAction.href}
                      className="ml-3 font-sans text-xs font-semibold tracking-normal text-indigo-600 normal-case hover:underline"
                    >
                      {n.headingAction.label}
                    </Link>
                  )}
                </p>
              )}
              {node}
              <span className="min-w-0">
                {n.href ? (
                  <Link href={n.href} className="block leading-tight font-semibold">
                    {n.label}
                  </Link>
                ) : (
                  <span className="block leading-tight font-semibold">{n.label}</span>
                )}
                {n.detail && <span className="line-clamp-2 block text-sm text-zinc-500">{n.detail}</span>}
              </span>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
