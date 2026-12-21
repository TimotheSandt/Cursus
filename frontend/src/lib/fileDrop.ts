/**
 * Glisser-déposer de fichiers : logique sans DOM, testée dans `fileDrop.test.ts`.
 * Les composants s'en servent via `useFileDrag` et `FileDropZone`.
 */

/** Formats que le serveur sait lire (voir `backend/app/documents/extract.py`). */
export const DOCUMENT_ACCEPT = [
  ".pdf,.docx,.txt,.md,.tex,.csv,.tsv,.json,.xml,.yaml,.yml,.html,.ipynb",
  ".sql,.c,.h,.cpp,.hpp,.cc,.cs,.java,.kt,.py,.r,.jl,.m,.js,.ts,.tsx,.php,.rb,.go,.rs,.swift",
  ".lua,.hs,.ml,.scala,.sh,.ps1,.asm,.s,.v,.sv,.vhd,.vhdl",
].join(",");
export const DOCUMENT_HINT = "PDF, DOCX, texte, code (.sql, .cpp, .py…), données (.csv, .json…) · 20 Mo max";

/** Vrai si l'objet glissé contient des fichiers (et pas un texte ou un lien de la page). */
export function carriesFiles(types: readonly string[] | null | undefined): boolean {
  return !!types && Array.from(types).includes("Files");
}

/**
 * Profondeur de survol : `dragenter` et `dragleave` se déclenchent aussi en passant d'un
 * élément enfant à un autre ; on compte les entrées et les sorties, et on ne quitte
 * l'état « survolé » que quand le compte revient à zéro. `drop` et `dragend` remettent à zéro.
 */
export function nextDragDepth(depth: number, event: string): number {
  if (event === "dragenter") return depth + 1;
  if (event === "dragleave") return Math.max(0, depth - 1);
  if (event === "drop" || event === "dragend") return 0;
  return depth;
}

export type UploadResult<T> = { uploaded: T[]; errors: string[] };

/**
 * Envoie les fichiers un par un (dans l'ordre) ; un fichier refusé n'arrête pas les suivants.
 * `onStart` reçoit le nom du fichier en cours, pour l'afficher.
 */
export async function uploadAll<T>(
  files: readonly File[],
  upload: (file: File) => Promise<T>,
  onStart: (name: string) => void = () => {},
): Promise<UploadResult<T>> {
  const result: UploadResult<T> = { uploaded: [], errors: [] };
  for (const file of files) {
    onStart(file.name);
    try {
      result.uploaded.push(await upload(file));
    } catch (e) {
      result.errors.push(`${file.name} : ${e instanceof Error ? e.message : String(e)}`);
    }
  }
  return result;
}
