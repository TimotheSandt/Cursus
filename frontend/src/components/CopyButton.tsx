"use client";

import { useState } from "react";

/** Copie `text` ; le texte reste affiché à côté, donc un échec se rattrape à la main. */
export function CopyButton({
  text,
  label = "Copier",
  className = "btn btn-ghost btn-sm",
  onCopied,
}: {
  text: string;
  label?: string;
  className?: string;
  onCopied?: () => void;
}) {
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");
  const copy = async () => {
    try {
      // `clipboard` n'existe qu'en https (ou sur localhost).
      await navigator.clipboard.writeText(text);
      setState("copied");
      onCopied?.();
    } catch {
      setState("failed");
    }
  };
  return (
    <button type="button" className={className} onClick={() => void copy()}>
      <span aria-live="polite">
        {state === "copied" ? "Copié ✓" : state === "failed" ? "Copie impossible, sélectionne-le" : label}
      </span>
    </button>
  );
}
