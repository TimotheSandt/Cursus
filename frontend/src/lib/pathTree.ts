/**
 * Tracé d'un chemin qui se sépare (NIV-07) : un seul trait ondulé, du tronc commun jusqu'au bout
 * de chaque branche. Quand il y a trop de branches pour la largeur, seuls les départs se voient,
 * puis la branche suivie ; les autres se rangent sur le côté et se rouvrent d'un clic (maquettes
 * validées par Timothe le 2026-12-25).
 */

import { isWalked, type NodeState, type PathPoint, type PathSegment, wavySegment, waveOffset } from "./path";

/** Étape du tracé ; `heading` : un titre au-dessus (place réservée). */
export type TreeItem = { state: NodeState; heading?: boolean };

export type TreeSpec = {
  /** Unique dans l'arbre. */
  key: string;
  items: TreeItem[];
  branches: TreeSpec[];
  /** Commencée par l'élève (elle ou une de ses suites). */
  started?: boolean;
  /** Là où en est l'élève. */
  chosen?: boolean;
};

/** Ce que l'élève a ouvert lui-même. */
export type TreeView = {
  /** Branches dépliées, de la plus ancienne à la plus récente. */
  opened: string[];
  /** Séparations dont les branches rangées sont toutes montrées. */
  listed: string[];
};

/** Position d'un nœud, et place de son texte : à droite du nœud, ou dessous. */
export type TreePoint = PathPoint & { below: boolean; labelWidth: number };

export type TreeLayout = {
  /** Nœuds des branches dépliées, par clé de branche (« tail » : la suite commune). */
  nodes: Record<string, TreePoint[]>;
  /**
   * Noms des branches dépliées, posés sur le trait : centrés sur `x` dans une colonne étroite
   * (`below`), sinon à partir de `x`. `folds` : l'élève peut la replier.
   */
  names: (PathPoint & { key: string; width: number; below: boolean; folds: boolean })[];
  /** Départs des branches repliées. */
  starts: (TreePoint & { key: string; stub: boolean })[];
  /** Branches rangées ensemble sur le côté, par séparation (`fork` : clé de la branche). */
  others: (TreePoint & { fork: string; keys: string[] })[];
  /** Bouton « Replier » d'une liste de branches rangées, ouverte. */
  closes: (PathPoint & { fork: string })[];
  segments: PathSegment[];
  /** Hauteur de la première séparation. */
  forkY: number;
  height: number;
};

/** Sous cette largeur de colonne, le texte d'un nœud passe dessous. */
const NARROW_COLUMN = 220;
/** À partir de cette largeur, trois branches tiennent côte à côte ; sinon deux. */
const WIDE = 620;
/** Largeur minimale d'un départ dans un éventail. */
const START_WIDTH = 104;
/** Largeur minimale, à côté d'une autre, d'une branche qui se sépare à son tour. */
const SPLIT_WIDTH = 250;
const TOP = 40;
const FORK_GAP = 170;
const HEADING_GAP = 44;
/** Du nœud au bord de son texte. */
const LABEL_X = 44;
const LIST_FIRST = 100;
const LIST_STEP = 84;
/** Du trait au départ d'une branche rangée sur le côté. */
const LIST_X = 92;

/** Place d'une liste sur le côté : du trait au bout de son texte. */
const LIST_WIDTH = LIST_X + LABEL_X + 100;

type Box = { left: number; width: number };

/** Branches au bout de l'arbre : autant de colonnes pour tout montrer. */
export function leafCount(tree: TreeSpec): number {
  return tree.branches.length ? tree.branches.reduce((n, b) => n + leafCount(b), 0) : 1;
}

/**
 * Branches dépliées à une séparation, dans l'ordre : toutes si elles tiennent dans `columns` ;
 * sinon celles que l'élève a ouvertes, celle où il en est, puis les autres commencées, en gardant
 * une place pour les branches rangées.
 */
export function shownBranches(branches: TreeSpec[], columns: number, opened: string[]): TreeSpec[] {
  if (branches.length <= columns) return branches;
  const rank = (b: TreeSpec) => {
    const i = opened.indexOf(b.key);
    return i >= 0 ? 3 + i : b.chosen ? 2 : b.started ? 1 : 0;
  };
  const kept = branches
    .filter((b) => rank(b) > 0)
    .sort((a, b) => rank(b) - rank(a))
    .slice(0, Math.max(1, columns - 1));
  return branches.filter((b) => kept.includes(b));
}

/** Colonnes données à chaque branche dépliée : une, puis le reste à celles qui en ont l'usage. */
function shareColumns(shown: TreeSpec[], columns: number): number[] {
  const share = shown.map(() => 1);
  let left = columns - shown.length;
  const order = shown
    .map((b, i) => ({ i, first: b.chosen ? 0 : b.started ? 1 : 2, need: leafCount(b) }))
    .sort((a, b) => a.first - b.first || a.i - b.i);
  for (const { i, need } of order) {
    const more = Math.max(0, Math.min(left, need - 1));
    share[i] += more;
    left -= more;
  }
  return share;
}

export function layoutTree(
  tree: TreeSpec,
  width: number,
  view: TreeView = { opened: [], listed: [] },
  tail: TreeItem[] = [],
): TreeLayout {
  const out: TreeLayout = {
    nodes: {},
    names: [],
    starts: [],
    others: [],
    closes: [],
    segments: [],
    forkY: 0,
    height: 0,
  };
  const most = width >= WIDE ? 3 : 2;
  let bottom = 0;
  /** Bouts des branches, d'où part la suite commune. */
  const ends: { at: PathPoint; state: NodeState }[] = [];

  const link = (from: PathPoint, to: PathPoint, walked: boolean) =>
    out.segments.push({ d: wavySegment(from, to), walked });

  /** Ce que devient une séparation dans une place donnée. */
  const plan = (t: TreeSpec, box: Box, columns: number) => {
    // Une branche qui se sépare encore a besoin de place : sinon, une seule à la fois.
    const tight = t.branches.some((b) => b.branches.length) && box.width / t.branches.length < SPLIT_WIDTH;
    const shown = shownBranches(t.branches, tight ? 1 : columns, view.opened);
    const rest = t.branches.filter((b) => !shown.includes(b));
    const fan = shown.length === 0 && box.width / t.branches.length >= START_WIDTH;
    // Une seule branche dépliée continue le trait ; les autres sont dans la marge.
    const aside = rest.length > 0 && shown.length > 1;
    const share = shareColumns(shown, columns - (aside ? 1 : 0));
    const total = share.reduce((n, s) => n + s, 0) + (aside ? 1 : 0);
    let left = box.left;
    const boxes = share.map((s) => {
      const found = { left, width: (box.width * s) / total };
      left += found.width;
      return found;
    });
    return { shown, rest, fan, aside, share, boxes, asideBox: { left, width: box.width / total } };
  };

  /** Abscisse du trait d'une branche : au milieu de ses suites, sinon à gauche de son texte. */
  const lineX = (t: TreeSpec, box: Box, columns: number): number => {
    const below = box.width < NARROW_COLUMN;
    // Assez à gauche pour le texte des nœuds, et pour une liste de branches sur le côté.
    const limit = box.left + Math.max(56, Math.min(box.width / 2, box.width - 225));
    const beside = box.left + Math.max(44, box.width - LIST_WIDTH);
    if (t.branches.length) {
      const p = plan(t, box, columns);
      if (p.fan) return Math.min(limit, box.left + box.width / 2);
      if (p.shown.length === 1) return Math.min(beside, lineX(p.shown[0], p.boxes[0], p.share[0]));
      if (p.shown.length === 0) return Math.min(beside, box.left + sideX(box.width));
      if (p.shown.length > 1) {
        const xs = p.shown.map((b, i) => lineX(b, p.boxes[i], p.share[i]));
        return Math.min(limit, (xs[0] + (p.aside ? p.asideBox.left + 40 : xs[xs.length - 1])) / 2);
      }
    }
    if (below) return box.left + box.width / 2;
    return box.left + sideX(box.width);
  };

  /** Suite de nœuds en zigzag doux, reliés entre eux. */
  const line = (key: string, items: TreeItem[], x: number, y: number, box: Box, below: boolean) => {
    const amplitude = below ? 9 : Math.min(36, Math.max(12, box.width * 0.05));
    const right = box.left + box.width;
    const points: TreePoint[] = [];
    items.forEach((item, i) => {
      if (i > 0) y += (below ? 152 : 100) + (item.heading ? HEADING_GAP : 0);
      const at = x + waveOffset(i) * amplitude;
      const labelWidth = below ? box.width - 12 : Math.max(80, right - at - LABEL_X - 8);
      points.push({ x: at, y, below, labelWidth });
      if (i > 0) link(points[i - 1], points[i], isWalked(item.state));
    });
    out.nodes[key] = points;
    const last = points.at(-1);
    if (last) bottom = Math.max(bottom, last.y + (below ? 100 : 40));
    return last;
  };

  /** Branches repliées l'une sous l'autre, chacune partant du trait. Renvoie ce trait. */
  const list = (branches: TreeSpec[], from: PathPoint, right: number): PathPoint[] => {
    const spine = [from];
    branches.forEach((b, i) => {
      const y = from.y + i * LIST_STEP;
      if (i > 0) spine.push({ x: from.x + waveOffset(i) * 8, y });
      const at = { x: from.x + LIST_X, y: y + LIST_FIRST };
      twig(spine[i], at, isWalked(branchState(b)));
      out.starts.push({
        ...at,
        key: b.key,
        below: false,
        labelWidth: Math.max(80, right - at.x - LABEL_X),
        stub: false,
      });
      bottom = Math.max(bottom, at.y + 40);
    });
    return spine;
  };

  const twig = (from: PathPoint, to: PathPoint, walked: boolean) =>
    out.segments.push({
      d: `M${r(from.x)} ${r(from.y)}C${r(from.x + 6)} ${r(from.y + (to.y - from.y) * 0.8)} ${r((from.x + to.x) / 2)} ${r(to.y)} ${r(to.x)} ${r(to.y)}`,
      walked,
    });

  const draw = (t: TreeSpec, x: number, y: number, box: Box, columns: number) => {
    const below = box.width < NARROW_COLUMN;
    const last = line(t.key, t.items, x, y, box, below);
    if (!last) return;
    if (!t.branches.length) {
      ends.push({ at: last, state: t.items[t.items.length - 1].state });
      return;
    }
    out.forkY ||= last.y;
    const { shown, rest, fan, aside, share, boxes, asideBox } = plan(t, box, columns);
    // Texte sous le nœud : le trait passe dessous, il lui faut plus de place.
    const fork = last.y + (below ? 50 : 0);
    const right = box.left + box.width;

    if (shown.length === 0) {
      if (!fan) {
        const spine = list(rest, last, right);
        spine.slice(1).forEach((p, i) => link(spine[i], p, false));
        return;
      }
      const cell = box.width / rest.length;
      rest.forEach((b, i) => {
        const at = { x: box.left + cell * (i + 0.5), y: fork + FORK_GAP };
        link(last, at, isWalked(branchState(b)));
        out.starts.push({ ...at, key: b.key, below: true, labelWidth: cell - 8, stub: !tail.length });
        ends.push({ at, state: "open" });
        bottom = Math.max(bottom, at.y + 170);
      });
      return;
    }

    let spine: PathPoint[] = [last];
    let gap = FORK_GAP;
    if (rest.length) {
      const open = view.listed.includes(t.key);
      // Seule branche dépliée : les autres partent du trait qui continue ; sinon, d'une colonne.
      const from = aside ? { x: asideBox.left + 40, y: fork + 60 } : last;
      if (open) {
        const found = list(rest, from, right);
        const end = from.y + LIST_FIRST + (rest.length - 1) * LIST_STEP;
        out.closes.push({ x: from.x + LIST_X, y: end + 44, fork: t.key });
        bottom = Math.max(bottom, end + 70);
        if (aside) {
          link(last, from, false);
          found.slice(1).forEach((p, i) => link(found[i], p, false));
        } else {
          spine = found;
          gap = end - last.y + 130;
        }
      } else {
        const at = aside
          ? { x: asideBox.left + asideBox.width / 2, y: fork + FORK_GAP }
          : { x: last.x + Math.min(190, Math.max(LIST_X, box.width * 0.22)), y: last.y + 108 };
        if (aside) link(last, at, false);
        else twig(last, at, false);
        out.others.push({
          ...at,
          fork: t.key,
          keys: rest.map((b) => b.key),
          below: aside,
          labelWidth: aside ? asideBox.width - 8 : Math.max(80, right - at.x - LABEL_X),
        });
        if (!aside) gap = 250;
        bottom = Math.max(bottom, at.y + 110);
      }
    }
    shown.forEach((b, i) => {
      const under = boxes[i].width < NARROW_COLUMN;
      const bx = lineX(b, boxes[i], share[i]);
      const headed = b.items[0]?.heading ? HEADING_GAP - 8 : 0;
      const by = fork + gap + headed;
      const walked = isWalked(b.items[0]?.state ?? "lock");
      const path = [...spine, { x: bx, y: by }];
      path.slice(1).forEach((p, j) => link(path[j], p, walked));
      out.names.push({
        key: b.key,
        x: under ? bx : Math.max(boxes[i].left, bx - 44),
        y: by - 54 - headed,
        below: under,
        width: boxes[i].width - 8,
        folds: rest.length > 0 && view.opened.includes(b.key),
      });
      draw(b, bx, by, boxes[i], share[i]);
    });
  };

  const box = { left: 0, width };
  const x = lineX(tree, box, most);
  draw(tree, x, TOP + (tree.items[0]?.heading ? HEADING_GAP : 0), box, most);
  if (tail.length) {
    const y = bottom + 90 + (tail[0].heading ? HEADING_GAP : 0);
    const low = bottom;
    line("tail", tail, x, y, box, false);
    const first = out.nodes.tail[0];
    for (const { at, state } of ends) {
      // Une branche plus courte descend d'abord en ondulant, puis rejoint la suite.
      const turn = { x: at.x, y: Math.max(at.y, low - 40) };
      if (turn.y > at.y + 60) link(at, turn, false);
      link(turn.y > at.y + 60 ? turn : at, first, state === "done" && isWalked(tail[0].state));
    }
  }
  out.height = bottom + 12;
  return out;
}

/** Trait d'une branche seule dans sa colonne. */
function sideX(width: number): number {
  return Math.min(200, Math.max(56, width * 0.16));
}

function r(n: number): number {
  return Math.round(n * 10) / 10;
}

/** État d'une branche repliée, en un seul nœud. */
export function branchState(branch: TreeSpec): NodeState {
  const all = branchItems(branch);
  if (all.length && all.every((i) => i.state === "done")) return "done";
  if (branch.started) return "now";
  return all[0]?.state === "lock" ? "lock" : "open";
}

function branchItems(branch: TreeSpec): TreeItem[] {
  return [...branch.items, ...branch.branches.flatMap(branchItems)];
}
