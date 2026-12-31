import { parseOptionalLimit } from "@/lib/coauthors";

/** Limite de son IA pour un cours à plusieurs, en dollars (vide : pas de limite). */
export function AuthorLimit({
  id,
  value,
  onChange,
  disabled,
}: {
  id: string;
  value: string;
  onChange: (value: string) => void;
  disabled?: boolean;
}) {
  const wrong = parseOptionalLimit(value) === undefined;
  return (
    <div className="grid gap-1 text-sm">
      <label htmlFor={id} className="flex flex-wrap items-center gap-3">
        <span className="min-w-40 flex-1">Au plus, en dollars, pour ce cours (vide : pas de limite)</span>
        <input
          id={id}
          inputMode="decimal"
          autoComplete="off"
          className="input w-24"
          value={value}
          disabled={disabled}
          aria-invalid={wrong}
          onChange={(e) => onChange(e.target.value)}
        />
      </label>
      {wrong && <p className="text-red-600">Entre 0,10 $ et 1000 $, ou rien.</p>}
    </div>
  );
}
