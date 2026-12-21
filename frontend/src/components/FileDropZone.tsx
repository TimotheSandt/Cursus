"use client";

import { useEffect, useRef, useState, type DragEvent, type ReactNode } from "react";
import { carriesFiles, DOCUMENT_ACCEPT, DOCUMENT_HINT, nextDragDepth } from "@/lib/fileDrop";

/**
 * Vrai tant que l'élève glisse des fichiers au-dessus de la page. Un fichier lâché hors
 * d'une zone de dépôt est ignoré (le navigateur l'ouvrirait sinon, et la page serait perdue).
 * `onStart` est appelé au moment où des fichiers entrent dans la fenêtre.
 */
export function useFileDrag(onStart?: () => void): boolean {
  const [dragging, setDragging] = useState(false);
  const latest = useRef(onStart);
  useEffect(() => {
    latest.current = onStart;
  });
  useEffect(() => {
    let depth = 0;
    const track = (e: globalThis.DragEvent) => {
      if (!carriesFiles(e.dataTransfer?.types)) return;
      if (e.type === "dragover" || e.type === "drop") {
        // Hors d'une zone de dépôt (qui a déjà répondu), le curseur montre qu'on ne peut pas lâcher.
        if (e.type === "dragover" && !e.defaultPrevented && e.dataTransfer)
          e.dataTransfer.dropEffect = "none";
        // Sans cela, le navigateur ouvre le fichier à la place de la page.
        e.preventDefault();
      }
      const before = depth;
      depth = nextDragDepth(depth, e.type);
      if (before === 0 && depth > 0) latest.current?.();
      setDragging(depth > 0);
    };
    const events = ["dragenter", "dragleave", "dragover", "drop", "dragend"] as const;
    for (const name of events) window.addEventListener(name, track);
    return () => {
      for (const name of events) window.removeEventListener(name, track);
    };
  }, []);
  return dragging;
}

/** Gestionnaires d'une zone de dépôt, avec l'état « fichiers au-dessus de la zone ». */
export function useDropTarget(onFiles: (files: File[]) => void, disabled = false) {
  const [depth, setDepth] = useState(0);
  const handle = (e: DragEvent<HTMLElement>) => {
    if (!carriesFiles(e.dataTransfer.types)) return;
    e.preventDefault();
    if (e.type === "dragover") {
      // Le curseur dit si on peut lâcher ici.
      e.dataTransfer.dropEffect = disabled ? "none" : "copy";
      return;
    }
    setDepth((d) => nextDragDepth(d, e.type));
    if (e.type === "drop" && !disabled && e.dataTransfer.files.length)
      onFiles(Array.from(e.dataTransfer.files));
  };
  return {
    over: depth > 0,
    handlers: { onDragEnter: handle, onDragLeave: handle, onDragOver: handle, onDrop: handle },
  };
}

/**
 * Zone « glisse tes fichiers ici ou clique pour choisir ». Elle s'allume dès que des fichiers
 * sont glissés au-dessus de la page, et plus fort quand ils sont au-dessus d'elle.
 */
export function FileDropZone({
  onFiles,
  busy = null,
  disabled = false,
  compact = false,
  label = "Glisse tes fichiers ici ou clique pour choisir",
  accept = DOCUMENT_ACCEPT,
  hint = DOCUMENT_HINT,
  inputLabel = "Importer des documents",
}: {
  onFiles: (files: File[]) => void;
  /** Nom du fichier en cours d'envoi. */
  busy?: string | null;
  disabled?: boolean;
  compact?: boolean;
  label?: ReactNode;
  /** Formats proposés par le sélecteur (vide : tout fichier). */
  accept?: string;
  hint?: ReactNode;
  inputLabel?: string;
}) {
  const input = useRef<HTMLInputElement>(null);
  const blocked = disabled || busy !== null;
  const pageDragging = useFileDrag();
  const { over, handlers } = useDropTarget(onFiles, blocked);
  const state = !blocked && over ? "over" : !blocked && pageDragging ? "ready" : "idle";
  const tone = {
    idle: "border-zinc-300 hover:border-indigo-400 dark:border-zinc-700",
    // Fichiers au-dessus de la page : la zone s'allume (encre en clair, soleil en sombre).
    ready: "border-indigo-500 bg-indigo-50 dark:border-amber-300 dark:bg-amber-400/10",
    // Au-dessus de la zone : trait plein rouille, halo.
    over: "border-solid border-red-600 bg-red-50 ring-4 ring-red-200 dark:border-red-400 dark:bg-red-500/30 dark:ring-red-500/40",
  }[state];
  return (
    <label
      data-testid="file-drop"
      data-state={state}
      className={`grid cursor-pointer place-items-center gap-1 rounded-xl border-2 border-dashed text-center transition-colors ${
        compact ? "p-4" : "gap-2 p-8"
      } ${tone}`}
      {...handlers}
    >
      <span className={compact ? "text-xl" : "text-3xl"} aria-hidden>
        {state === "idle" ? "📄" : "📥"}
      </span>
      <span className="font-medium">
        {busy
          ? `Import de ${busy}…`
          : state === "over"
            ? "Lâche pour importer"
            : state === "ready"
              ? "Dépose tes fichiers ici"
              : label}
      </span>
      <span className="text-sm text-zinc-500">{hint}</span>
      <input
        ref={input}
        type="file"
        multiple
        accept={accept || undefined}
        className="sr-only"
        aria-label={inputLabel}
        disabled={blocked}
        onChange={(e) => {
          const files = Array.from(e.target.files ?? []);
          e.target.value = "";
          if (files.length) onFiles(files);
        }}
      />
    </label>
  );
}
