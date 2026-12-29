"use client";

import { useState } from "react";
import { api } from "@/lib/api";

/** « Signaler » un cours du catalogue à l'administrateur. */
export function ReportCourse({ courseId }: { courseId: number }) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [state, setState] = useState<"idle" | "busy" | "sent">("idle");
  const [error, setError] = useState<string | null>(null);

  if (state === "sent") {
    return (
      <p role="status" className="text-sm text-zinc-500">
        Merci, ton signalement est envoyé à l&apos;administrateur.
      </p>
    );
  }
  if (!open) {
    return (
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="w-fit text-sm text-zinc-500 hover:underline"
      >
        Signaler ce cours
      </button>
    );
  }
  return (
    <form
      className="grid gap-2 text-sm"
      onSubmit={(e) => {
        e.preventDefault();
        setState("busy");
        setError(null);
        api.reportCourse(courseId, reason.trim()).then(
          () => setState("sent"),
          (err: unknown) => {
            setState("idle");
            setError(err instanceof Error ? err.message : String(err));
          },
        );
      }}
    >
      <label className="grid gap-1">
        Qu&apos;est-ce qui ne va pas ?
        <textarea
          required
          minLength={3}
          maxLength={500}
          rows={2}
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          className="input"
        />
      </label>
      {error && (
        <p role="alert" className="text-red-600">
          {error}
        </p>
      )}
      <div className="flex gap-3">
        <button type="submit" className="btn btn-sm" disabled={state === "busy" || reason.trim().length < 3}>
          Envoyer
        </button>
        <button type="button" className="btn btn-ghost btn-sm" onClick={() => setOpen(false)}>
          Annuler
        </button>
      </div>
    </form>
  );
}
