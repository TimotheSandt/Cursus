/** Calculs des scènes 3D, sans three.js : maille d'une surface et placement des étiquettes. */

import type { SceneSurface } from "./blocks";
import { compileExpr } from "./expr";

/** Côtés de la maille : assez fin pour une courbe lisse, léger à recalculer. */
export const SURFACE_CELLS = 48;

export type SurfaceMesh = {
  /** x, y, z de chaque point (y = 0 là où la hauteur n'existe pas). */
  positions: Float32Array;
  /** Hauteur de 0 (point le plus bas) à 1 (le plus haut), pour la couleur. */
  levels: Float32Array;
  /** Triangles, sans ceux qui touchent un point sans hauteur. */
  triangles: number[];
  /** Segments du quadrillage dessiné sur la surface (une ligne toutes les 4 mailles). */
  lines: number[];
};

export function surfaceMesh(
  surface: SceneSurface,
  scope: Record<string, number>,
  cells = SURFACE_CELLS,
): SurfaceMesh {
  const side = cells + 1;
  const positions = new Float32Array(side * side * 3);
  const heights = new Float32Array(side * side);
  const compiled = compileExpr(surface.expr);
  const at: Record<string, number> = { ...scope };
  let low = Infinity;
  let high = -Infinity;
  for (let j = 0; j < side; j++) {
    for (let i = 0; i < side; i++) {
      const k = j * side + i;
      at.x = surface.x_min + ((surface.x_max - surface.x_min) * i) / cells;
      at.z = surface.z_min + ((surface.z_max - surface.z_min) * j) / cells;
      let y = NaN;
      if (!(compiled instanceof Error)) {
        try {
          const value: unknown = compiled.evaluate(at);
          if (typeof value === "number" && Number.isFinite(value)) y = value;
        } catch {
          // Expression illisible en ce point : pas de surface ici.
        }
      }
      heights[k] = y;
      positions[k * 3] = at.x;
      positions[k * 3 + 1] = Number.isNaN(y) ? 0 : y;
      positions[k * 3 + 2] = at.z;
      if (y < low) low = y;
      if (y > high) high = y;
    }
  }
  const span = high > low ? high - low : 1;
  const levels = heights.map((y) => (Number.isNaN(y) ? 0 : (y - low) / span));
  const ok = (...points: number[]) => points.every((p) => !Number.isNaN(heights[p]));
  const triangles: number[] = [];
  const lines: number[] = [];
  for (let j = 0; j < side; j++) {
    for (let i = 0; i < side; i++) {
      const a = j * side + i;
      const right = a + 1;
      const below = a + side;
      if (i < cells && j < cells) {
        if (ok(a, below, right)) triangles.push(a, below, right);
        if (ok(right, below, below + 1)) triangles.push(right, below, below + 1);
      }
      if (i < cells && j % 4 === 0 && ok(a, right)) lines.push(a, right);
      if (j < cells && i % 4 === 0 && ok(a, below)) lines.push(a, below);
    }
  }
  return { positions, levels, triangles, lines };
}

type Point = [number, number, number];

/**
 * Cadrage d'une scène avec des surfaces : caméra tournée vers leur milieu, assez loin pour les
 * voir en entier et assez haute pour voir dedans. `camera` donne la direction voulue par l'IA.
 */
export function frameSurfaces(
  surfaces: SceneSurface[],
  scope: Record<string, number>,
  camera: number[],
): { position: Point; target: Point } {
  const position: Point = [camera[0], camera[1], camera[2]];
  if (!surfaces.length) return { position, target: [0, 0, 0] };
  const min = [Infinity, Infinity, Infinity];
  const max = [-Infinity, -Infinity, -Infinity];
  for (const surface of surfaces) {
    const { positions } = surfaceMesh(surface, scope, 12);
    positions.forEach((v, i) => {
      min[i % 3] = Math.min(min[i % 3], v);
      max[i % 3] = Math.max(max[i % 3], v);
    });
  }
  const target = min.map((v, i) => (v + max[i]) / 2) as Point;
  const radius = Math.hypot(...min.map((v, i) => (max[i] - v) / 2));
  const [dx, dz] = [camera[0] - target[0], camera[2] - target[2]];
  const flat = Math.hypot(dx, dz) || 1;
  const dy = Math.max(camera[1] - target[1], flat * 0.8);
  const distance = Math.hypot(dx, dy, dz);
  // Champ vertical de 50° : la sphère qui contient les surfaces tient dans l'image.
  const scale = Math.max(distance, radius / Math.sin((25 * Math.PI) / 180)) / distance;
  return { position: [target[0] + dx * scale, target[1] + dy * scale, target[2] + dz * scale], target };
}

/** Une expression dépend-elle du temps `t` ? (sinon, rien à recalculer à chaque image) */
export function usesTime(expr: string): boolean {
  return /(^|[^\w.])t(?!\w)/.test(expr);
}

export type LabelBox = {
  /** Point visé, en pixels : l'étiquette est centrée juste au-dessus. */
  x: number;
  y: number;
  width: number;
  height: number;
  /** Distance à la caméra : la plus proche l'emporte. */
  depth: number;
};

/**
 * Étiquettes à montrer : jamais l'une sur l'autre. Une étiquette qui en recouvrirait une plus
 * proche est cachée ; la légende sous la scène les donne toutes.
 */
export function visibleLabels(boxes: (LabelBox | null)[], gap = 4): boolean[] {
  const shown: LabelBox[] = [];
  const visible = boxes.map(() => false);
  const order = boxes
    .map((box, i) => ({ box, i }))
    .filter((e): e is { box: LabelBox; i: number } => e.box !== null)
    .sort((a, b) => a.box.depth - b.box.depth || a.i - b.i);
  for (const { box, i } of order) {
    const clash = shown.some(
      (s) =>
        Math.abs(s.x - box.x) < (s.width + box.width) / 2 + gap &&
        box.y - box.height < s.y + gap &&
        s.y - s.height < box.y + gap,
    );
    if (clash) continue;
    shown.push(box);
    visible[i] = true;
  }
  return visible;
}
