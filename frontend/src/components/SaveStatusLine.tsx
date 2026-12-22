import { saveStatusText, type SaveStatus } from "@/lib/autosave";

/** État le plus utile à montrer quand deux enregistrements tournent en même temps. */
export function combined(...statuses: SaveStatus[]): SaveStatus {
  for (const s of ["error", "saving", "pending", "saved"] as const) if (statuses.includes(s)) return s;
  return "idle";
}

/** Petite ligne qui dit si les réglages sont enregistrés. */
export function SaveStatusLine({ status }: { status: SaveStatus }) {
  return (
    <p
      role="status"
      aria-live="polite"
      className={`justify-self-end text-xs ${status === "error" ? "text-red-600" : status === "saved" ? "text-emerald-600" : "text-zinc-500"}`}
    >
      {saveStatusText(status)}
    </p>
  );
}
