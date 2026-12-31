"use client";

import Link from "next/link";
import { type ReactNode, useEffect, useRef, useState } from "react";
import { branchState, layoutTree, type TreePoint, type TreeSpec, type TreeView } from "@/lib/pathTree";
import { nodeSize, PathLine, type PathNode, PathNodeMark } from "./PathView";

export type PathBranch = {
  /** Unique dans l'arbre. */
  key: string;
  name: string;
  nodes: PathNode[];
  branches?: PathBranch[];
  started?: boolean;
  chosen?: boolean;
  /** Étiquette à côté du nom (« en cours », « ✓ terminé »). */
  tag?: string;
  /** Ce qu'il y a dedans, quand la branche est repliée (« 2 niveaux, puis 3 chemins »). */
  summary: string;
};

const TRUNK = "";

/** Largeur de l'élément, suivie quand la fenêtre change. */
function useWidth() {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(720);
  useEffect(() => {
    if (!ref.current) return;
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, []);
  return { ref, width };
}

function specOf(b: PathBranch): TreeSpec {
  return {
    key: b.key,
    items: b.nodes.map((n) => ({ state: n.state, heading: !!n.heading })),
    branches: (b.branches ?? []).map(specOf),
    started: b.started,
    chosen: b.chosen,
  };
}

function flatten(b: PathBranch): PathBranch[] {
  return [b, ...(b.branches ?? []).flatMap(flatten)];
}

/**
 * Un seul chemin qui se sépare : le tronc commun, d'où partent les branches (qui peuvent se
 * séparer à leur tour), et, s'il y en a une, la suite commune où elles se rejoignent. Trop de
 * branches pour la largeur : elles se replient (voir `lib/pathTree.ts`) et s'ouvrent d'un clic.
 */
export function BranchingPath({
  head,
  branches,
  tail = [],
  label,
  forkId,
}: {
  head: PathNode[];
  branches: PathBranch[];
  tail?: PathNode[];
  label: string;
  /** Ancre posée à la première séparation. */
  forkId?: string;
}) {
  const { ref, width } = useWidth();
  const [view, setView] = useState<TreeView>({ opened: [], listed: [] });
  const trunk: PathBranch = { key: TRUNK, name: label, nodes: head, branches, summary: "" };
  const byKey = new Map(flatten(trunk).map((b) => [b.key, b]));
  const spec = specOf(trunk);
  const layout = layoutTree(
    spec,
    width,
    view,
    tail.map((n) => ({ state: n.state, heading: !!n.heading })),
  );
  // Le parcouru par-dessus : à une séparation, les traits se superposent.
  const segments = [...layout.segments].sort((a, b) => Number(a.walked) - Number(b.walked));

  const open = (key: string) =>
    setView((v) => ({
      opened: [...v.opened.filter((k) => k !== key), key],
      listed: v.listed.filter((fork) => !byKey.get(fork)?.branches?.some((b) => b.key === key)),
    }));
  const fold = (key: string) => setView((v) => ({ ...v, opened: v.opened.filter((k) => k !== key) }));
  const list = (fork: string, on: boolean) =>
    setView((v) => ({ ...v, listed: on ? [...v.listed, fork] : v.listed.filter((k) => k !== fork) }));

  return (
    <div ref={ref} className="relative w-full" style={{ height: layout.height }}>
      <svg className="absolute inset-0 overflow-visible" width={width} height={layout.height} aria-hidden>
        <PathLine segments={segments} />
        {layout.starts
          .filter((s) => s.stub)
          .map((s) => (
            <Stub key={s.key} x={s.x} y={s.y + 100} splits={!!byKey.get(s.key)?.branches?.length} />
          ))}
      </svg>
      {forkId && <span id={forkId} className="absolute scroll-mt-24" style={{ top: layout.forkY }} />}
      {[...byKey.values()]
        .filter((b) => layout.nodes[b.key])
        .map((b) => {
          const name = layout.names.find((n) => n.key === b.key);
          return (
            <section key={b.key} aria-label={b.key === TRUNK ? label : `Chemin ${b.name}`}>
              {name && (
                <div
                  className={`absolute flex -translate-y-1/2 flex-wrap items-center gap-1 ${name.below ? "-translate-x-1/2 justify-center" : ""}`}
                  style={{ left: name.x, top: name.y, maxWidth: name.width, width: "max-content" }}
                >
                  <h3
                    className={`rounded-full border-2 bg-[var(--card)] px-3 py-0.5 text-center font-sans text-sm leading-tight font-bold ${
                      b.started ? "border-[var(--navy)]" : "border-[var(--lock)]"
                    }`}
                  >
                    {b.name}
                  </h3>
                  {b.tag && <span className="tag tag-moss">{b.tag}</span>}
                  {name.folds && (
                    <TextButton onClick={() => fold(b.key)} label={`Replier le chemin ${b.name}`}>
                      Replier
                    </TextButton>
                  )}
                </div>
              )}
              <ol aria-label={b.key === TRUNK ? label : `Étapes : ${b.name}`}>
                {b.nodes.map((n, i) => (
                  <TreeNode key={n.key} node={n} at={layout.nodes[b.key][i]} />
                ))}
              </ol>
            </section>
          );
        })}
      {layout.starts.map((s) => {
        const b = byKey.get(s.key);
        if (!b) return null;
        const state = branchState(specOf(b));
        return (
          <FoldedMark
            key={s.key}
            at={s}
            glyph={state === "done" ? "✓" : "+"}
            label={`Afficher le chemin ${b.name}`}
            title={b.name}
            detail={[b.summary, b.tag].filter(Boolean).join(" · ")}
            onClick={() => open(b.key)}
          />
        );
      })}
      {layout.others.map((o) => {
        const names = o.keys.map((k) => byKey.get(k)?.name).join(", ");
        const many = o.keys.length > 1;
        return (
          <FoldedMark
            key={o.fork}
            at={o}
            glyph={`+${o.keys.length}`}
            label={`Afficher ${many ? `les ${o.keys.length} autres chemins` : "l'autre chemin"} : ${names}`}
            title={many ? `${o.keys.length} autres chemins` : "1 autre chemin"}
            detail={names}
            action="Afficher"
            onClick={() => list(o.fork, true)}
          />
        );
      })}
      {layout.closes.map((c) => (
        <div
          key={c.fork}
          className="absolute -translate-x-1/2 -translate-y-1/2"
          style={{ left: c.x, top: c.y }}
        >
          <TextButton onClick={() => list(c.fork, false)} label="Ranger les autres chemins">
            Ranger
          </TextButton>
        </div>
      ))}
      {tail.length > 0 && (
        <ol aria-label="Suite commune">
          {tail.map((n, i) => (
            <TreeNode key={n.key} node={n} at={layout.nodes.tail[i]} />
          ))}
        </ol>
      )}
    </div>
  );
}

function TextButton({
  onClick,
  label,
  children,
}: {
  onClick: () => void;
  label: string;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={label}
      className="bg-[var(--paper)] px-1 text-sm text-indigo-600 hover:underline dark:text-indigo-300"
    >
      {children}
    </button>
  );
}

/** Amorce sous un départ : la branche continue, ou se sépare encore. */
function Stub({ x, y, splits }: { x: number; y: number; splits: boolean }) {
  return (splits ? [-20, 0, 20] : [0]).map((dx) => (
    <path
      key={dx}
      d={`M${x} ${y}C${x + 4} ${y + 18} ${x + dx - 4} ${y + 16} ${x + dx} ${y + 38}`}
      fill="none"
      strokeLinecap="round"
      style={{ stroke: "var(--lock)" }}
      strokeWidth={3}
      strokeDasharray="1 8"
    />
  ));
}

/** Pose un nœud (premier enfant) et son texte, à droite ou dessous. */
function Placed({ at, size, children }: { at: TreePoint; size: number; children: ReactNode }) {
  return at.below ? (
    <div
      className="absolute flex flex-col items-center gap-1 text-center"
      style={{ top: at.y - size / 2, left: at.x - at.labelWidth / 2, width: at.labelWidth }}
    >
      {children}
    </div>
  ) : (
    <div className="absolute flex items-center gap-3" style={{ top: at.y - size / 2, left: at.x - size / 2 }}>
      {children}
    </div>
  );
}

/** Branche repliée, ou plusieurs branches rangées ensemble : un bouton qui les ouvre. */
function FoldedMark({
  at,
  glyph,
  label,
  title,
  detail,
  action,
  onClick,
}: {
  at: TreePoint;
  glyph: string;
  label: string;
  title: string;
  detail: string;
  action?: string;
  onClick: () => void;
}) {
  return (
    <Placed at={at} size={48}>
      <button
        type="button"
        onClick={onClick}
        aria-expanded={false}
        aria-label={label}
        className="node node-open !h-12 !w-12"
      >
        {glyph}
      </button>
      {/* Même action que le bouton rond, pour une cible plus large à la souris et au doigt. */}
      <button
        type="button"
        onClick={onClick}
        tabIndex={-1}
        aria-hidden
        className={`bg-[var(--paper)] ${at.below ? "text-center" : "text-left"}`}
        style={{ width: at.below ? undefined : "max-content", maxWidth: at.labelWidth }}
      >
        <span className="line-clamp-2 text-sm leading-tight font-bold">{title}</span>
        <span className="line-clamp-2 text-xs leading-tight text-zinc-500">{detail}</span>
        {action && <span className="text-xs text-indigo-600 dark:text-indigo-300">{action}</span>}
      </button>
    </Placed>
  );
}

function TreeNode({ node: n, at }: { node: PathNode; at: TreePoint }) {
  const size = nodeSize(n.state);
  return (
    <li data-state={n.state}>
      {n.heading && (
        <p
          className={`eyebrow absolute line-clamp-1 bg-[var(--paper)] px-1 ${at.below ? "text-center" : ""}`}
          style={{
            top: at.y - size / 2 - 10,
            transform: at.below ? "translate(-50%, -100%)" : "translateY(-100%)",
            left: at.below ? at.x : at.x - size / 2 - 4,
            maxWidth: at.below ? at.labelWidth : at.labelWidth + 60,
          }}
        >
          {n.heading}
        </p>
      )}
      <Placed at={at} size={size}>
        <PathNodeMark node={n} />
        <span
          className={at.below ? "bg-[var(--paper)] px-1" : ""}
          style={{ width: at.below ? undefined : "max-content", maxWidth: at.labelWidth }}
        >
          {n.href ? (
            <Link href={n.href} className="line-clamp-2 leading-tight font-semibold">
              {n.label}
            </Link>
          ) : (
            <span className="line-clamp-2 leading-tight font-semibold">{n.label}</span>
          )}
          {n.detail && <span className="line-clamp-2 text-sm leading-tight text-zinc-500">{n.detail}</span>}
        </span>
      </Placed>
    </li>
  );
}
