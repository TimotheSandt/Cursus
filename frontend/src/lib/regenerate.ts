/** Sources d'un cours qu'on régénère : pages à relire, documents ajoutés ou retirés. */

import type { SourceCheck } from "./api";

/** Pages relues d'office : celles dont le contenu a changé. */
export function checkedSources(checks: SourceCheck[]): number[] {
  return checks
    .filter((c) => c.state === "changed" || c.state === "very_different")
    .map((c) => c.document_id);
}

export function sourcesPlan({
  current,
  checks,
  reread,
  added,
  removed,
}: {
  /** Documents du cours. */
  current: number[];
  checks: SourceCheck[];
  /** Pages à importer à nouveau. */
  reread: number[];
  added: number[];
  removed: number[];
}): { documents: number[]; reread: SourceCheck[]; changed: boolean } {
  const documents = [...current.filter((id) => !removed.includes(id)), ...added];
  const again = checks.filter((c) => reread.includes(c.document_id) && documents.includes(c.document_id));
  return {
    documents,
    reread: again,
    changed: again.length > 0 || added.length > 0 || documents.length < current.length,
  };
}
