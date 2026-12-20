/**
 * Petits sons de réussite, synthétisés (aucun fichier). Coupables : le choix est gardé dans le
 * navigateur. Jamais de son pour une erreur.
 */

const KEY = "cursus:sons";
const EVENT = "cursus:sons";

export function soundsOn(): boolean {
  if (typeof window === "undefined") return false;
  try {
    return window.localStorage.getItem(KEY) !== "off";
  } catch {
    return false;
  }
}

export function setSoundsOn(on: boolean): void {
  try {
    window.localStorage.setItem(KEY, on ? "on" : "off");
  } catch {
    // Stockage refusé (navigation privée) : le choix vaut pour la page.
  }
  window.dispatchEvent(new Event(EVENT));
}

/** Pour useSyncExternalStore. */
export function subscribeSounds(onChange: () => void): () => void {
  window.addEventListener(EVENT, onChange);
  window.addEventListener("storage", onChange);
  return () => {
    window.removeEventListener(EVENT, onChange);
    window.removeEventListener("storage", onChange);
  };
}

let context: AudioContext | null = null;

function audio(): AudioContext | null {
  if (!soundsOn() || typeof window === "undefined" || !("AudioContext" in window)) return null;
  context ??= new AudioContext();
  if (context.state === "suspended") void context.resume();
  return context;
}

/** Joue des notes (fréquence en Hz, début et durée en secondes). */
function notes(list: [number, number, number][], volume = 0.08): void {
  const ctx = audio();
  if (!ctx) return;
  const t0 = ctx.currentTime;
  for (const [freq, start, length] of list) {
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = "triangle";
    osc.frequency.value = freq;
    gain.gain.setValueAtTime(0.0001, t0 + start);
    gain.gain.exponentialRampToValueAtTime(volume, t0 + start + 0.02);
    gain.gain.exponentialRampToValueAtTime(0.0001, t0 + start + length);
    osc.connect(gain).connect(ctx.destination);
    osc.start(t0 + start);
    osc.stop(t0 + start + length + 0.05);
  }
}

/** Bonne réponse : deux notes qui montent, un peu plus haut à chaque bonne réponse d'affilée. */
export function playCorrect(combo = 1): void {
  const lift = 2 ** (Math.min(combo - 1, 6) / 12);
  notes([
    [660 * lift, 0, 0.12],
    [880 * lift, 0.08, 0.18],
  ]);
}

/** Fin d'étape : petit arpège. */
export function playFinish(): void {
  notes([
    [523, 0, 0.18],
    [659, 0.1, 0.18],
    [784, 0.2, 0.18],
    [1047, 0.3, 0.4],
  ]);
}

/** Niveau supérieur ou coffre ouvert : fanfare courte. */
export function playFanfare(): void {
  notes(
    [
      [784, 0, 0.14],
      [784, 0.14, 0.14],
      [784, 0.28, 0.14],
      [1047, 0.42, 0.6],
    ],
    0.1,
  );
}
