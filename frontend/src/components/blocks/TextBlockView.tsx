import type { TextBlock } from "@/lib/blocks";
import { Markdown } from "./Markdown";

export function TextBlockView({ block }: { block: TextBlock }) {
  return <Markdown>{block.markdown}</Markdown>;
}
