import { compile, type EvalFunction } from "mathjs";

const cache = new Map<string, EvalFunction | Error>();

/** Compile une expression math.js (avec cache). Renvoie une Error si elle est illisible. */
export function compileExpr(expr: string): EvalFunction | Error {
  let compiled = cache.get(expr);
  if (!compiled) {
    try {
      compiled = compile(expr);
    } catch (e) {
      compiled = e instanceof Error ? e : new Error(String(e));
    }
    cache.set(expr, compiled);
  }
  return compiled;
}

/** Évalue une expression en nombre réel ; NaN si erreur ou résultat non réel. */
export function evalNumber(expr: string, scope: Record<string, number>): number {
  const compiled = compileExpr(expr);
  if (compiled instanceof Error) return NaN;
  try {
    const value: unknown = compiled.evaluate({ ...scope });
    return typeof value === "number" ? value : NaN;
  } catch {
    return NaN;
  }
}
