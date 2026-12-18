/**
 * Tracé du chemin d'un cours (maquette M05) : des nœuds posés en zigzag doux, reliés par une
 * ligne ondulée. La partie parcourue est à l'encre pleine ; la partie à venir est en pointillés,
 * mais garde les mêmes ondulations (demande de Timothe du 2026-12-18).
 */

/** État d'un nœud : fait, en cours (là où en est l'élève), ouvert, ou pas encore accessible. */
export type NodeState = "done" | "now" | "open" | "lock";

export type PathPoint = { x: number; y: number };

export type PathSegment = {
  /** Commande SVG (une courbe de Bézier cubique entre deux nœuds). */
  d: string;
  /** Segment déjà parcouru (trait plein) ou à venir (pointillés). */
  walked: boolean;
};

export type PathLayout = {
  points: PathPoint[];
  segments: PathSegment[];
  width: number;
  height: number;
};

export type PathOptions = {
  /** Distance verticale entre deux nœuds. */
  step?: number;
  /** Écart horizontal maximal du zigzag, de part et d'autre du centre. */
  amplitude?: number;
  /** Abscisse du centre du chemin. */
  center?: number;
  /** Marge en haut et en bas. */
  margin?: number;
  /** Ordonnées imposées (par exemple pour laisser la place à un titre de module). */
  gaps?: number[];
};

/** Décalage horizontal du nœud i : une vague régulière gauche, centre, droite, centre… */
export function waveOffset(i: number): number {
  // « + 0 » transforme -0 en 0.
  return Math.round(Math.sin((i * Math.PI) / 2) * 1000) / 1000 + 0;
}

/** Un segment est parcouru quand le nœud d'arrivée est fait ou en cours. */
export function isWalked(to: NodeState): boolean {
  return to === "done" || to === "now";
}

/**
 * Place les nœuds et calcule les segments ondulés qui les relient.
 * `gaps[i]` (facultatif) ajoute un espace vertical avant le nœud i.
 */
export function layoutPath(states: NodeState[], options: PathOptions = {}): PathLayout {
  const { step = 96, amplitude = 56, center = 120, margin = 40, gaps = [] } = options;
  const points: PathPoint[] = [];
  let y = margin;
  states.forEach((_, i) => {
    if (i > 0) y += step;
    y += gaps[i] ?? 0;
    points.push({ x: center + waveOffset(i) * amplitude, y });
  });
  const segments: PathSegment[] = [];
  for (let i = 1; i < points.length; i++) {
    segments.push({ d: wavySegment(points[i - 1], points[i]), walked: isWalked(states[i]) });
  }
  return {
    points,
    segments,
    width: center * 2,
    height: (points.at(-1)?.y ?? 0) + margin,
  };
}

/**
 * Courbe en S entre deux nœuds : elle part et arrive verticalement, et se gonfle sur le côté
 * même quand les deux nœuds sont l'un au-dessus de l'autre, pour que tout le chemin ondule.
 */
export function wavySegment(a: PathPoint, b: PathPoint): string {
  const dy = b.y - a.y;
  // Côté du gonflement : à l'opposé du sens du zigzag, ou à droite si les nœuds sont alignés.
  const bulge = a.x === b.x ? 28 : 0;
  const c1 = { x: a.x + bulge, y: a.y + dy * 0.5 };
  const c2 = { x: b.x - bulge, y: b.y - dy * 0.5 };
  const f = (n: number) => Math.round(n * 10) / 10;
  return `M${f(a.x)} ${f(a.y)}C${f(c1.x)} ${f(c1.y)} ${f(c2.x)} ${f(c2.y)} ${f(b.x)} ${f(b.y)}`;
}
