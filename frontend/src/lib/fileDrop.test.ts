import { describe, expect, it } from "vitest";
import { carriesFiles, nextDragDepth, uploadAll } from "./fileDrop";

describe("carriesFiles", () => {
  it("reconnaît des fichiers glissés", () => {
    expect(carriesFiles(["Files"])).toBe(true);
    expect(carriesFiles(["application/x-moz-file", "Files"])).toBe(true);
  });
  it("ignore un texte ou un lien glissé depuis la page", () => {
    expect(carriesFiles(["text/plain"])).toBe(false);
    expect(carriesFiles(["text/uri-list", "text/html"])).toBe(false);
    expect(carriesFiles([])).toBe(false);
    expect(carriesFiles(null)).toBe(false);
  });
});

describe("nextDragDepth", () => {
  it("reste survolé en passant d'un enfant à l'autre", () => {
    let depth = 0;
    for (const event of ["dragenter", "dragenter", "dragleave", "dragenter", "dragleave"]) {
      depth = nextDragDepth(depth, event);
    }
    expect(depth).toBe(1);
    expect(nextDragDepth(depth, "dragleave")).toBe(0);
  });
  it("revient à zéro au dépôt ou à l'abandon, jamais en dessous", () => {
    expect(nextDragDepth(3, "drop")).toBe(0);
    expect(nextDragDepth(2, "dragend")).toBe(0);
    expect(nextDragDepth(0, "dragleave")).toBe(0);
    expect(nextDragDepth(2, "dragover")).toBe(2);
  });
});

describe("uploadAll", () => {
  const file = (name: string) => new File(["x"], name);

  it("envoie dans l'ordre et continue après un refus", async () => {
    const started: string[] = [];
    const result = await uploadAll(
      [file("a.pdf"), file("photo.jpg"), file("b.md")],
      async (f) => {
        if (f.name.endsWith(".jpg")) throw new Error("Format non pris en charge");
        return f.name.toUpperCase();
      },
      (name) => started.push(name),
    );
    expect(started).toEqual(["a.pdf", "photo.jpg", "b.md"]);
    expect(result.uploaded).toEqual(["A.PDF", "B.MD"]);
    expect(result.errors).toEqual(["photo.jpg : Format non pris en charge"]);
  });
});
