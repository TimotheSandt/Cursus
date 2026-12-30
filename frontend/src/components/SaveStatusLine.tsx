import { saveStatusText, type SaveStatus } from "@/lib/autosave";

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
