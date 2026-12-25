import Link from "next/link";
import type { ReactNode } from "react";
import { layoutPath, type NodeState, type PathSegment } from "@/lib/path";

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

/** Diamètre du nœud, en pixels. */
export function nodeSize(state: NodeState): number {
  return state === "now" ? 64 : 56;
}

/** Le nœud lui-même (rond, carré ou coffre), avec son lien s'il est ouvert. */
export function PathNodeMark({ node: n }: { node: PathNode }) {
  const cls = `node ${STATE_CLASS[n.state]} ${n.shape === "test" ? "node-test" : ""} ${
    n.shape === "chest" && n.state !== "done" && n.state !== "now" ? "node-chest" : ""
  }`;
  return n.href ? (
    <Link href={n.href} className={cls} aria-label={n.ariaLabel}>
      {n.glyph}
    </Link>
  ) : (
    <span className={cls} role="img" aria-label={n.ariaLabel}>
      {n.glyph}
    </span>
  );
}

/** Le trait, sous les nœuds : plein là où on est passé, en pointillés ensuite. */
export function PathLine({ segments }: { segments: PathSegment[] }) {
  return segments.map((s, i) => (
    <path
      key={i}
      d={s.d}
      fill="none"
      strokeLinecap="round"
      style={{ stroke: s.walked ? "var(--ink-line)" : "var(--lock)" }}
      strokeWidth={s.walked ? 5 : 4}
      strokeDasharray={s.walked ? undefined : "2 12"}
    />
  ));
}

/**
 * Chemin visible du cours (maquette M05) : nœuds en zigzag reliés par une ligne ondulée, pleine
 * jusqu'à l'étape en cours puis en pointillés ondulés.
 */
export function PathView({ nodes, label }: { nodes: PathNode[]; label: string }) {
  const layout = layoutPath(
    nodes.map((n) => n.state),
    {
      center: 80,
      amplitude: 44,
      step: 92,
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
        <PathLine segments={layout.segments} />
      </svg>
      <ol aria-label={label}>
        {nodes.map((n, i) => {
          const p = layout.points[i];
          const size = nodeSize(n.state);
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
              <PathNodeMark node={n} />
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
