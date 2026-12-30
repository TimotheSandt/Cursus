export type PlayerChoice = { name: string; friend: boolean };

/** Même pseudo, sans tenir compte des majuscules ni des accents (comme le serveur). */
export function pseudoKey(name: string): string {
  return name.trim().normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase();
}

/** Pseudos à proposer : les amis d'abord (tous si rien n'est tapé), puis les autres comptes. */
export function playerChoices(
  typed: string,
  friends: string[],
  found: string[] | null,
  exclude: string[] = [],
  max = 8,
): PlayerChoice[] {
  const key = pseudoKey(typed);
  const seen = new Set(exclude.map(pseudoKey));
  const out: PlayerChoice[] = [];
  const add = (name: string, friend: boolean) => {
    if (seen.has(pseudoKey(name))) return;
    seen.add(pseudoKey(name));
    out.push({ name, friend });
  };
  // Ceux qui commencent par le texte, puis ceux qui le contiennent.
  for (const name of friends) if (pseudoKey(name).startsWith(key)) add(name, true);
  for (const name of friends) if (pseudoKey(name).includes(key)) add(name, true);
  for (const name of found ?? []) add(name, false);
  return out.slice(0, max);
}

/** Pseudo exact parmi ceux qu'on connaît ; undefined : pas encore de réponse du serveur. */
export function exactPlayer(
  typed: string,
  friends: string[],
  found: string[] | null,
): string | null | undefined {
  const key = pseudoKey(typed);
  const match = [...friends, ...(found ?? [])].find((name) => pseudoKey(name) === key);
  if (match) return match;
  return found === null ? undefined : null;
}
