/**
 * Exercices avec l'assistant (EXE-*) : logique sans DOM, testée dans `exercises.test.ts`.
 */
import type { ExerciseFile, ExerciseStatus, ExerciseSummary } from "./api";

export const STATUSES: { value: ExerciseStatus; label: string; icon: string; tag: string }[] = [
  { value: "a_faire", label: "À faire", icon: "○", tag: "" },
  { value: "en_cours", label: "En cours", icon: "◐", tag: "tag-sun" },
  { value: "fait", label: "Fait", icon: "●", tag: "tag-moss" },
];

export function statusInfo(status: ExerciseStatus) {
  return STATUSES.find((s) => s.value === status) ?? STATUSES[0];
}

/** « 1,2 Ko », « 3,4 Mo ». */
export function fileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} o`;
  const units = ["Ko", "Mo", "Go"];
  let value = bytes / 1024;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${value.toLocaleString("fr-FR", { maximumFractionDigits: 1 })} ${units[unit]}`;
}

const ICONS: [string[], string][] = [
  [["sql", "db", "sqlite"], "🗄️"],
  [["csv", "tsv", "xlsx", "xls", "json", "jsonl", "xml", "yaml", "yml"], "📊"],
  [["pdf", "docx", "doc", "odt", "txt", "md", "tex", "rst"], "📄"],
  [["png", "jpg", "jpeg", "gif", "webp", "svg", "bmp"], "🖼️"],
  [["zip", "tar", "gz", "7z", "rar"], "🗜️"],
  [["ipynb"], "📓"],
];

/** Icône d'un fichier d'après son extension (code par défaut quand il est lisible). */
export function fileIcon(file: Pick<ExerciseFile, "kind" | "readable">): string {
  const found = ICONS.find(([kinds]) => kinds.includes(file.kind));
  if (found) return found[1];
  return file.readable ? "💻" : "📦";
}

/** Langage pour la coloration d'un bloc de code (Markdown) d'après l'extension. */
export function codeLanguage(kind: string): string {
  const map: Record<string, string> = {
    cpp: "cpp",
    cc: "cpp",
    cxx: "cpp",
    hpp: "cpp",
    h: "c",
    c: "c",
    py: "python",
    js: "javascript",
    ts: "typescript",
    tsx: "tsx",
    sql: "sql",
    java: "java",
    rs: "rust",
    go: "go",
    sh: "bash",
    json: "json",
    yml: "yaml",
    yaml: "yaml",
    md: "markdown",
  };
  return map[kind] ?? "";
}

/** Fichiers du sujet d'abord, puis le travail ; chacun dans son ordre d'arrivée. */
export function splitFiles(files: ExerciseFile[]): { subject: ExerciseFile[]; work: ExerciseFile[] } {
  return {
    subject: files.filter((f) => f.role === "sujet"),
    work: files.filter((f) => f.role === "travail"),
  };
}

/** Combien d'exercices sont faits, en cours, à faire. */
export function progressOf(exercises: Pick<ExerciseSummary, "status">[]): Record<ExerciseStatus, number> {
  const out: Record<ExerciseStatus, number> = { a_faire: 0, en_cours: 0, fait: 0 };
  for (const e of exercises) out[e.status] += 1;
  return out;
}

/** Résumé d'un outil lancé par l'assistant, pour l'en-tête repliable. */
export function toolTitle(run: { tool: string; args: Record<string, unknown> }): string {
  if (run.tool === "sql") return "🗄️ Requête SQL vérifiée dans une base de test";
  if (run.tool === "image") {
    const what =
      { info: "informations", zoom: "zoom", enhance: "retouche" }[String(run.args.tool)] ?? "outil";
    return `🔍 Image ${String(run.args.file ?? "")} : ${what}`;
  }
  return `🛠️ ${run.tool}`;
}

/** Texte de la confirmation avant de demander la solution complète. */
export const SOLUTION_CONFIRM =
  "L'assistant va te donner la solution complète de l'exercice, expliquée. Tu es sûr ? Essayer encore un peu avec des indices fait souvent mieux retenir.";

/** Début d'un énoncé en texte simple (sans les marques Markdown), pour une liste. */
export function plainPreview(markdown: string, length = 160): string {
  const text = markdown
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/[`*_#>]/g, "")
    .replace(/\s+/g, " ")
    .trim();
  return text.length > length ? `${text.slice(0, length - 1)}…` : text;
}
