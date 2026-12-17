import katex from "katex";
import type { MathBlock } from "@/lib/blocks";

export function MathBlockView({ block }: { block: MathBlock }) {
  const html = katex.renderToString(block.latex, { displayMode: true, throwOnError: false });
  return (
    <figure className="my-2">
      <div className="overflow-x-auto" dangerouslySetInnerHTML={{ __html: html }} />
      {block.caption && (
        <figcaption className="text-center text-sm text-zinc-500">{block.caption}</figcaption>
      )}
    </figure>
  );
}
