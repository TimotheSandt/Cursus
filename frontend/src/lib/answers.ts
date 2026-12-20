/** Vérification des réponses aux exercices (fonctions pures, testées). */

export function normalizeText(value: string): string {
  return value
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLowerCase()
    .replace(/[\s.,;:!?'"’«»()-]+/g, " ")
    .trim();
}

export function checkFillBlank(input: string, answers: string[]): boolean {
  const given = normalizeText(input);
  return given.length > 0 && answers.some((a) => normalizeText(a) === given);
}

/** Accepte la virgule décimale française. Renvoie null si ce n'est pas un nombre. */
export function parseNumber(input: string): number | null {
  const cleaned = input.trim().replace(/\s/g, "").replace(",", ".");
  if (cleaned === "") return null;
  const value = Number(cleaned);
  return Number.isFinite(value) ? value : null;
}

export function checkNumeric(input: string, answer: number, tolerance: number): boolean {
  const value = parseNumber(input);
  if (value === null) return false;
  // Petite marge pour les erreurs d'arrondi flottant.
  return Math.abs(value - answer) <= tolerance + 1e-9 * Math.max(1, Math.abs(answer));
}

export function checkOrdering(current: string[], expected: string[]): boolean {
  return current.length === expected.length && current.every((item, i) => item === expected[i]);
}

function hash(text: string): number {
  let h = 2166136261;
  for (let i = 0; i < text.length; i++) {
    h ^= text.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

/**
 * Mélange déterministe (même résultat côté serveur et client, pas de Math.random).
 * Garantit un ordre différent de l'original quand c'est possible.
 */
export function shuffleDeterministic<T>(items: T[], seed: string): T[] {
  const out = [...items];
  let state = hash(seed) || 1;
  const next = () => {
    state ^= state << 13;
    state ^= state >>> 17;
    state ^= state << 5;
    return (state >>> 0) / 4294967296;
  };
  for (let i = out.length - 1; i > 0; i--) {
    const j = Math.floor(next() * (i + 1));
    [out[i], out[j]] = [out[j], out[i]];
  }
  if (out.length > 1 && out.every((item, i) => item === items[i])) {
    out.push(out.shift() as T);
  }
  return out;
}

/** Nombre suivi d'une unité éventuelle (« 42,195 km » → 42.195 et « km »). */
function numberWithUnit(text: string): { value: number; unit: string } | null {
  const match = /^\s*(-?\d[\d\s\u202f]*(?:[.,]\d+)?)\s*([^\d]{0,20})$/.exec(text);
  const value = match ? parseNumber(match[1]) : null;
  return match && value !== null ? { value, unit: normalizeText(match[2]) } : null;
}

/**
 * Ordre d'affichage des choix d'un QCM écrit par une IA, qui place souvent la bonne réponse
 * au même endroit : des nombres de même unité (ou des années) vont du plus petit au plus
 * grand, « Vrai » passe avant « Faux », le reste est mélangé (de façon déterministe,
 * d'après `seed`).
 * Renvoie les indices des choix, dans l'ordre où les montrer.
 */
export function choiceOrder(choices: string[], seed: string): number[] {
  const indices = choices.map((_, i) => i);
  const plain = choices.map(normalizeText);
  if (plain.length === 2 && plain.includes("vrai") && plain.includes("faux")) {
    return plain[0] === "vrai" ? [0, 1] : [1, 0];
  }
  // Seulement des nombres distincts de même unité : « 3 étapes » / « 3D » se mélangent.
  const numbers = choices.map(numberWithUnit);
  const values = numbers.map((n) => n?.value);
  if (
    numbers.every((n) => n !== null && n.unit === numbers[0]?.unit) &&
    new Set(values).size === values.length
  ) {
    return indices.sort((a, b) => (values[a] as number) - (values[b] as number));
  }
  return shuffleDeterministic(indices, seed);
}
