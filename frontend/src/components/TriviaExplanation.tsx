import { explanationParts } from "@/lib/culture";

/** Explication d'une réponse : le passage qui la montre est mis en avant, le reste est normal. */
export function TriviaExplanation({ text, highlight }: { text: string; highlight?: string | null }) {
  const { before, key, after } = explanationParts(text, highlight);
  return (
    <p>
      {before}
      {key && (
        <mark className="rounded bg-amber-200 box-decoration-clone px-1 py-0.5 font-bold text-inherit dark:bg-amber-800">
          {key}
        </mark>
      )}
      {after}
    </p>
  );
}
