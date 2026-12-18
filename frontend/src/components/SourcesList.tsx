import type { Source } from "@/lib/api";

export function SourcesList({
  sources,
  numbered = false,
}: {
  sources: (Source & { ref?: number })[];
  numbered?: boolean;
}) {
  if (!sources.length) return null;
  return (
    <ul className="grid gap-2 text-sm">
      {sources.map((s, i) => (
        <li key={i} className="rounded-lg border border-zinc-200 p-2 dark:border-zinc-800">
          <p className="font-medium">
            {numbered && s.ref ? `[S${s.ref}] ` : ""}
            {s.url ? (
              <a
                href={s.url}
                target="_blank"
                rel="noopener noreferrer"
                className="text-indigo-600 hover:underline"
              >
                🌐 {s.filename}
              </a>
            ) : (
              <>📄 {s.filename}</>
            )}
            {s.page ? `, page ${s.page}` : ""}
          </p>
          <p className="mt-1 text-zinc-600 dark:text-zinc-400">« {s.excerpt} »</p>
        </li>
      ))}
    </ul>
  );
}
