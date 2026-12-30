/** Modèles à proposer : la liste du fournisseur si elle a été lue (à jour), sinon les connus. */
export function modelChoices(known: string[], fromProvider: string[] | undefined): string[] {
  return [...new Set(fromProvider?.length ? fromProvider : known)];
}
