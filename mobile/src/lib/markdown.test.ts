import { describe, expect, it } from "vitest";
import { parseInline, parseMarkdown } from "./markdown";

describe("parseInline", () => {
  it("repère gras, italique, code et formules", () => {
    expect(parseInline("La **loi** d'*Ohm* : `U` = $RI$.")).toEqual([
      { kind: "text", text: "La " },
      { kind: "bold", text: "loi" },
      { kind: "text", text: " d'" },
      { kind: "italic", text: "Ohm" },
      { kind: "text", text: " : " },
      { kind: "code", text: "U" },
      { kind: "text", text: " = " },
      { kind: "math", text: "RI" },
      { kind: "text", text: "." },
    ]);
  });
  it("ne touche ni aux noms en snake_case ni aux prix", () => {
    for (const text of ["snake_case et autre_chose", "5 $ et 10 $", "$5 et $10", "a_b_c"]) {
      expect(parseInline(text)).toEqual([{ kind: "text", text }]);
    }
    expect(parseInline("un _mot_ et $x$")).toEqual([
      { kind: "text", text: "un " },
      { kind: "italic", text: "mot" },
      { kind: "text", text: " et " },
      { kind: "math", text: "x" },
    ]);
  });
  it("laisse le texte sans marque tel quel", () => {
    expect(parseInline("2 * 3 = 6")).toEqual([{ kind: "text", text: "2 * 3 = 6" }]);
  });
});

describe("parseMarkdown", () => {
  it("découpe titres, paragraphes et listes", () => {
    const blocks = parseMarkdown("## Le courant\n\nDes charges\nqui bougent.\n\n- un\n- deux\n\n1. a\n2. b");
    expect(blocks.map((b) => b.kind)).toEqual(["heading", "paragraph", "list", "list"]);
    expect(blocks[1]).toEqual({
      kind: "paragraph",
      inlines: [{ kind: "text", text: "Des charges qui bougent." }],
    });
    expect(blocks[2]).toMatchObject({
      kind: "list",
      ordered: false,
      items: [[{ text: "un" }], [{ text: "deux" }]],
    });
    expect(blocks[3]).toMatchObject({ kind: "list", ordered: true });
  });
  it("reconnaît citations, code et formules en bloc", () => {
    const blocks = parseMarkdown(
      "> À retenir\n> vraiment\n\n```\nprint(1)\n```\n\n$$\nE = mc^2\n$$\n\n$$ a+b $$",
    );
    expect(blocks).toEqual([
      { kind: "quote", inlines: [{ kind: "text", text: "À retenir vraiment" }] },
      { kind: "code", text: "print(1)" },
      { kind: "math", text: "E = mc^2" },
      { kind: "math", text: "a+b" },
    ]);
  });
  it("limite les titres au niveau 3", () => {
    expect(parseMarkdown("#### Petit")[0]).toMatchObject({ kind: "heading", level: 3 });
  });
});
