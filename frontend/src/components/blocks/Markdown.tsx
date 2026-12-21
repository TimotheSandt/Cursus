import ReactMarkdown from "react-markdown";
import rehypeKatex from "rehype-katex";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";

/**
 * Texte Markdown avec formules. `gfm` : tableaux, cases et texte barré en plus (fiche de
 * révision) ; le reste de l'application garde le Markdown simple.
 */
export function Markdown({ children, gfm = false }: { children: string; gfm?: boolean }) {
  return (
    <div className="prose-cursus">
      <ReactMarkdown
        remarkPlugins={gfm ? [remarkGfm, remarkMath] : [remarkMath]}
        rehypePlugins={[rehypeKatex]}
      >
        {children}
      </ReactMarkdown>
    </div>
  );
}
