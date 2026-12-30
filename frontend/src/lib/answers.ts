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

/** Tirages de 0 à 1 (exclu), toujours les mêmes pour une même graine (pas de Math.random). */
function randomFrom(seed: string): () => number {
  let state = hash(seed) || 1;
  return () => {
    state ^= state << 13;
    state ^= state >>> 17;
    state ^= state << 5;
    return (state >>> 0) / 4294967296;
  };
}

function shuffle<T>(items: T[], next: () => number): T[] {
  const out = [...items];
  for (let i = out.length - 1; i > 0; i--) {
    const j = Math.floor(next() * (i + 1));
    [out[i], out[j]] = [out[j], out[i]];
  }
  return out;
}

/**
 * Mélange déterministe (même résultat côté serveur et client, pas de Math.random).
 * Garantit un ordre différent de l'original quand c'est possible (exercices à remettre en
 * ordre) : ne pas s'en servir pour les choix d'un QCM, cela favorise certaines places.
 */
export function shuffleDeterministic<T>(items: T[], seed: string): T[] {
  const out = shuffle(items, randomFrom(seed));
  if (out.length > 1 && out.every((item, i) => item === items[i])) {
    out.push(out.shift() as T);
  }
  return out;
}

type Choices = { question: string; choices: string[]; correct_index: number };

/**
 * Ordre d'affichage des choix de chaque QCM d'une leçon ou d'un test : indices des choix, dans
 * l'ordre où les montrer. La place de la bonne réponse est tirée au sort parmi celles qui ont
 * le moins servi dans les QCM précédents (à une près) : aucune place ne domine, et rien n'est
 * prévisible. « Vrai » passe toujours avant « Faux ».
 * Même règle que `display_orders` (backend/app/mcq.py), qui sert à la culture générale.
 */
export function quizOrders(quizzes: Choices[]): number[][] {
  const used = new Map<number, number[]>();
  return quizzes.map(({ question, choices, correct_index }) => {
    const plain = choices.map(normalizeText);
    if (plain.length === 2 && plain.includes("vrai") && plain.includes("faux")) {
      return plain[0] === "vrai" ? [0, 1] : [1, 0];
    }
    const next = randomFrom(`${question}/${choices.join("/")}`);
    const counts = used.get(choices.length) ?? choices.map(() => 0);
    used.set(choices.length, counts);
    const least = Math.min(...counts);
    const places = counts.flatMap((n, place) => (n <= least + 1 ? [place] : []));
    const place = places[Math.floor(next() * places.length)];
    counts[place] += 1;
    const order = shuffle(
      choices.map((_, i) => i).filter((i) => i !== correct_index),
      next,
    );
    order.splice(place, 0, correct_index);
    return order;
  });
}
