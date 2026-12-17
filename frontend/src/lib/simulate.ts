import type { SimVariable } from "./blocks";
import { evalNumber } from "./expr";

export const MAX_STEPS = 12000;

export type SimResult = {
  t: number[];
  series: Record<string, number[]>;
  /** Raison de l'arrêt anticipé (valeur non définie), sinon null. */
  error: string | null;
};

/**
 * Intègre le système dX/dt = f(X, t) par Runge-Kutta d'ordre 4, pas fixe.
 * S'arrête proprement si une valeur devient non définie (NaN, infini).
 */
export function simulate(
  variables: SimVariable[],
  params: Record<string, number>,
  duration: number,
  // Pas de 5 ms au plus (borné pour garder un recalcul rapide quand on bouge un curseur).
  steps = Math.min(MAX_STEPS, Math.max(1000, Math.ceil(duration / 0.005))),
): SimResult {
  const names = variables.map((v) => v.name);
  const dt = duration / steps;
  const t: number[] = [0];
  const series: Record<string, number[]> = Object.fromEntries(names.map((n) => [n, []]));

  let state = variables.map((v) => evalNumber(v.initial, params));
  if (state.some((x) => !Number.isFinite(x))) {
    return { t: [], series, error: "valeur initiale non définie" };
  }
  names.forEach((n, i) => series[n].push(state[i]));

  // Un seul objet de portée, mis à jour à chaque évaluation (évite des milliers d'allocations).
  const scope: Record<string, number> = { ...params };
  const derivative = (s: number[], time: number) => {
    scope.t = time;
    names.forEach((n, i) => {
      scope[n] = s[i];
    });
    return variables.map((v) => evalNumber(v.derivative, scope));
  };
  const add = (s: number[], k: number[], h: number) => s.map((x, i) => x + h * k[i]);

  for (let step = 1; step <= steps; step++) {
    const time = (step - 1) * dt;
    const k1 = derivative(state, time);
    const k2 = derivative(add(state, k1, dt / 2), time + dt / 2);
    const k3 = derivative(add(state, k2, dt / 2), time + dt / 2);
    const k4 = derivative(add(state, k3, dt), time + dt);
    const next = state.map((x, i) => x + (dt / 6) * (k1[i] + 2 * k2[i] + 2 * k3[i] + k4[i]));
    if (next.some((x) => !Number.isFinite(x))) {
      return { t, series, error: `valeur non définie à t = ${(step * dt).toFixed(2)} s` };
    }
    state = next;
    t.push(step * dt);
    names.forEach((n, i) => series[n].push(state[i]));
  }
  return { t, series, error: null };
}
