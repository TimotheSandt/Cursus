import { describe, expect, it } from "vitest";
import type { ExerciseFile } from "./api";
import {
  codeLanguage,
  fileIcon,
  fileSize,
  plainPreview,
  progressOf,
  splitFiles,
  statusInfo,
  toolTitle,
} from "./exercises";

const file = (over: Partial<ExerciseFile>): ExerciseFile => ({
  id: 1,
  role: "travail",
  filename: "a.cpp",
  kind: "cpp",
  media_type: "text/plain",
  size: 10,
  readable: true,
  mine: true,
  created_at: "",
  ...over,
});

describe("exercises", () => {
  it("donne une taille lisible", () => {
    expect(fileSize(512)).toBe("512 o");
    expect(fileSize(1536)).toBe("1,5 Ko");
    expect(fileSize(5 * 1024 * 1024)).toBe("5 Mo");
  });
  it("choisit une icône par format", () => {
    expect(fileIcon({ kind: "sql", readable: true })).toBe("🗄️");
    expect(fileIcon({ kind: "cpp", readable: true })).toBe("💻");
    expect(fileIcon({ kind: "bin", readable: false })).toBe("📦");
    expect(codeLanguage("hpp")).toBe("cpp");
    expect(codeLanguage("inconnu")).toBe("");
  });
  it("sépare le sujet du travail", () => {
    const { subject, work } = splitFiles([file({ id: 1 }), file({ id: 2, role: "sujet" })]);
    expect(subject.map((f) => f.id)).toEqual([2]);
    expect(work.map((f) => f.id)).toEqual([1]);
  });
  it("compte l'avancement", () => {
    expect(progressOf([{ status: "fait" }, { status: "fait" }, { status: "en_cours" }])).toEqual({
      a_faire: 0,
      en_cours: 1,
      fait: 2,
    });
    expect(statusInfo("fait").label).toBe("Fait");
  });
  it("résume un outil lancé", () => {
    expect(toolTitle({ tool: "sql", args: {} })).toContain("SQL");
    expect(toolTitle({ tool: "image", args: { file: "a.png", tool: "zoom" } })).toBe("🔍 Image a.png : zoom");
  });
  it("résume un énoncé sans Markdown", () => {
    expect(plainPreview("1. Donne la **moyenne** de `note`\n\n```sql\nSELECT 1;\n```\nFin")).toBe(
      "1. Donne la moyenne de note Fin",
    );
    expect(plainPreview("a".repeat(200), 10)).toBe("aaaaaaaaa…");
  });
});
