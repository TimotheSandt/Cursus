/** Modèles à proposer : ceux du fournisseur d'abord (s'ils ont été lus), puis les connus. */
export function modelChoices(known: string[], fromProvider: string[] | undefined): string[] {
  return [...new Set([...(fromProvider ?? []), ...known])];
}
