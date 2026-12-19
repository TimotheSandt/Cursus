/**
 * Markdown simple des leçons, découpé pour un rendu natif (fonctions pures, testées).
 * Couvre ce que l'IA écrit le plus : titres, paragraphes, listes, citations, gras, italique,
 * code et formules en ligne ($…$, affichées telles quelles en attendant un vrai rendu : GAPS).
 */

export type Inline =
  | { kind: "text"; text: string }
  | { kind: "bold"; text: string }
  | { kind: "italic"; text: string }
  | { kind: "code"; text: string }
  | { kind: "math"; text: string };

export type MdBlock =
  | { kind: "heading"; level: 1 | 2 | 3; inlines: Inline[] }
  | { kind: "paragraph"; inlines: Inline[] }
  | { kind: "list"; ordered: boolean; items: Inline[][] }
  | { kind: "quote"; inlines: Inline[] }
  | { kind: "code"; text: string }
  | { kind: "math"; text: string };

// « _ » n'ouvre ni ne ferme au milieu d'un mot (snake_case) ; « $ » ne touche pas d'espace à
// l'intérieur (« 5 $ et 10 $ » reste du texte).
const W = "A-Za-z0-9À-ÿ";
const INLINE = new RegExp(
  [
    "\\*\\*[^*]+\\*\\*",
    `(?<![${W}_])__[^_]+__(?![${W}_])`,
    "\\*[^*\\s][^*]*\\*",
    `(?<![${W}_])_[^_\\s](?:[^_]*[^_\\s])?_(?![${W}_])`,
    "`[^`]+`",
    "\\$(?!\\s)[^$\\n]*[^$\\s]\\$|\\$[^$\\s]\\$",
  ].join("|"),
  "g",
);

export function parseInline(text: string): Inline[] {
  const out: Inline[] = [];
  let last = 0;
  for (const match of text.matchAll(INLINE)) {
    const token = match[0];
    const at = match.index ?? 0;
    if (at > last) out.push({ kind: "text", text: text.slice(last, at) });
    if ((token.startsWith("**") || token.startsWith("__")) && token.length > 4)
      out.push({ kind: "bold", text: token.slice(2, -2) });
    else if (token.startsWith("`")) out.push({ kind: "code", text: token.slice(1, -1) });
    else if (token.startsWith("$")) out.push({ kind: "math", text: token.slice(1, -1) });
    else out.push({ kind: "italic", text: token.slice(1, -1) });
    last = at + token.length;
  }
  if (last < text.length) out.push({ kind: "text", text: text.slice(last) });
  return out;
}

const BULLET = /^\s*[-*+]\s+(.*)$/;
const NUMBERED = /^\s*\d+[.)]\s+(.*)$/;

export function parseMarkdown(markdown: string): MdBlock[] {
  const lines = markdown.replace(/\r\n/g, "\n").split("\n");
  const blocks: MdBlock[] = [];
  let paragraph: string[] = [];
  const flush = () => {
    if (paragraph.length) blocks.push({ kind: "paragraph", inlines: parseInline(paragraph.join(" ")) });
    paragraph = [];
  };

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const trimmed = line.trim();
    if (!trimmed) {
      flush();
      continue;
    }
    const fence = trimmed.startsWith("```") ? "```" : trimmed.startsWith("$$") ? "$$" : null;
    if (fence) {
      flush();
      // Formule ou code sur une seule ligne : « $$ x^2 $$ ».
      if (fence === "$$" && trimmed.length > 4 && trimmed.endsWith("$$")) {
        blocks.push({ kind: "math", text: trimmed.slice(2, -2).trim() });
        continue;
      }
      const body: string[] = [];
      i++;
      while (i < lines.length && !lines[i].trim().startsWith(fence)) body.push(lines[i++]);
      const text = body.join("\n");
      blocks.push(fence === "```" ? { kind: "code", text } : { kind: "math", text: text.trim() });
      continue;
    }
    const heading = /^(#{1,6})\s+(.*)$/.exec(trimmed);
    if (heading) {
      flush();
      const level = Math.min(heading[1].length, 3) as 1 | 2 | 3;
      blocks.push({ kind: "heading", level, inlines: parseInline(heading[2]) });
      continue;
    }
    if (trimmed.startsWith(">")) {
      flush();
      const quote: string[] = [];
      while (i < lines.length && lines[i].trim().startsWith(">"))
        quote.push(lines[i++].trim().slice(1).trim());
      i--;
      blocks.push({ kind: "quote", inlines: parseInline(quote.join(" ")) });
      continue;
    }
    const bullet = BULLET.exec(line);
    const numbered = NUMBERED.exec(line);
    if (bullet || numbered) {
      flush();
      const ordered = !bullet;
      const pattern = ordered ? NUMBERED : BULLET;
      const items: Inline[][] = [];
      while (i < lines.length) {
        const item = pattern.exec(lines[i]);
        if (item) items.push(parseInline(item[1]));
        else if (lines[i].trim() && /^\s{2,}/.test(lines[i]) && items.length) {
          // Suite de l'élément précédent sur la ligne d'après.
          items[items.length - 1] = [...items[items.length - 1], ...parseInline(` ${lines[i].trim()}`)];
        } else break;
        i++;
      }
      i--;
      blocks.push({ kind: "list", ordered, items });
      continue;
    }
    paragraph.push(trimmed);
  }
  flush();
  return blocks;
}
