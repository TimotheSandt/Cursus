"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { api, type Suggestion, type SuggestionKind } from "@/lib/api";
import { APPLY_LABELS, STATUS_LABELS } from "@/lib/profile";
import { usePolling, useResource } from "@/lib/useResource";
import { buttonClass } from "./blocks/Feedback";

/** `applied` : indice quand la leçon peut être mise à jour (celle de l'élève). */
const KINDS: { kind: SuggestionKind; label: string; hint: string; applied: string }[] = [
  {
    kind: "content",
    label: "Le contenu",
    hint: "Une erreur, un oubli, une imprécision… L'IA vérifie avant de la retenir.",
    applied: "Une erreur, un oubli, une imprécision… L'IA vérifie, puis met à jour la partie concernée.",
  },
  {
    kind: "pedagogy",
    label: "La façon d'apprendre",
    hint: "Plus d'exemples, moins de texte, une idée d'exercice sympa… Retenu pour tes prochains cours.",
    applied:
      "Plus d'exemples, moins de texte, une idée d'exercice sympa… Appliqué à cette leçon et retenu pour tes prochains cours.",
  },
];

/** Suggestions de l'élève, relues par l'IA, avec leur verdict. Sur une leçon ou en général. */
export function SuggestPanel({
  lessonId,
  compact = false,
  editable = false,
  onApply,
}: {
  lessonId?: number;
  compact?: boolean;
  /** La leçon est à ce compte : une suggestion acceptée la met à jour. */
  editable?: boolean;
  /** Une suggestion commence ou finit de modifier la leçon. */
  onApply?: (suggestion: Suggestion) => void;
}) {
  const [open, setOpen] = useState(!compact);
  const [kind, setKind] = useState<SuggestionKind>("content");
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const fetcher = useCallback(() => api.listSuggestions(lessonId), [lessonId]);
  const { data: suggestions, reload } = useResource(fetcher);
  const mine = lessonId ? suggestions : suggestions?.filter((s) => s.lesson_id === null);
  usePolling(Boolean(mine?.some((s) => s.status === "pending" || s.apply_status === "running")), reload);
  const seen = useRef(new Map<number, Suggestion["apply_status"]>());
  useEffect(() => {
    for (const s of suggestions ?? []) {
      const before = seen.current.get(s.id);
      seen.current.set(s.id, s.apply_status);
      if (before !== undefined && before !== s.apply_status) onApply?.(s);
    }
  }, [suggestions, onApply]);

  const send = async (e: FormEvent) => {
    e.preventDefault();
    if (text.trim().length < 5 || sending) return;
    setSending(true);
    setError(null);
    try {
      await api.suggest({ kind, text: text.trim(), lessonId });
      setText("");
      reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSending(false);
    }
  };

  const act = async (action: () => Promise<unknown>) => {
    setError(null);
    try {
      await action();
      reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  if (!open) {
    return (
      <button
        type="button"
        className="w-fit text-sm text-zinc-500 hover:underline"
        onClick={() => setOpen(true)}
      >
        💡 Une remarque sur cette leçon ?
      </button>
    );
  }

  return (
    <section
      className="grid gap-3 rounded-xl border border-zinc-200 p-4 dark:border-zinc-800"
      aria-label="Suggestions"
    >
      <h2 className="font-semibold">💡 {lessonId ? "Une remarque sur cette leçon ?" : "Une suggestion ?"}</h2>
      <form onSubmit={send} className="grid gap-2">
        <fieldset className="flex flex-wrap gap-4 text-sm">
          <legend className="sr-only">Sur quoi porte ta suggestion</legend>
          {KINDS.map((k) => (
            <label key={k.kind} className="flex items-center gap-2">
              <input
                type="radio"
                name="suggestion-kind"
                checked={kind === k.kind}
                onChange={() => setKind(k.kind)}
              />
              {k.label}
            </label>
          ))}
        </fieldset>
        <p className="text-xs text-zinc-500">
          {KINDS.find((k) => k.kind === kind)?.[editable ? "applied" : "hint"]}
        </p>
        <textarea
          aria-label="Ta suggestion"
          value={text}
          onChange={(e) => setText(e.target.value)}
          rows={3}
          maxLength={2000}
          className="rounded-lg border-2 border-zinc-300 bg-transparent px-3 py-2 text-sm dark:border-zinc-700"
          placeholder={
            kind === "content"
              ? "Ex. : l'unité de la résistance est l'ohm, pas le volt."
              : "Ex. : j'aimerais plus de schémas."
          }
        />
        <button type="submit" className={`${buttonClass} w-fit`} disabled={sending || text.trim().length < 5}>
          {sending ? "Envoi…" : "Envoyer"}
        </button>
      </form>
      {error && <p className="text-sm text-red-600">{error}</p>}
      {mine && mine.length > 0 && (
        <ul className="grid gap-2 text-sm">
          {mine.map((s) => (
            <SuggestionItem
              key={s.id}
              suggestion={s}
              onRetry={() => act(() => api.retrySuggestion(s.id))}
              onApply={() => act(() => api.applySuggestion(s.id))}
              onDelete={() => act(() => api.deleteSuggestion(s.id))}
            />
          ))}
        </ul>
      )}
    </section>
  );
}

export function SuggestionItem({
  suggestion: s,
  onRetry,
  onApply,
  onDelete,
}: {
  suggestion: Suggestion;
  onRetry?: () => void;
  onApply?: () => void;
  onDelete?: () => void;
}) {
  return (
    <li className="grid gap-1 rounded-lg bg-zinc-100 px-3 py-2 dark:bg-zinc-900" data-status={s.status}>
      <p>
        <span className="text-zinc-500">{s.kind === "content" ? "Contenu" : "Pédagogie"} · </span>
        {s.text}
      </p>
      <p className="text-xs">
        <strong>{STATUS_LABELS[s.status]}</strong>
        {s.domain && <span className="text-zinc-500"> · {s.domain}</span>}
        {s.reason && <span> — {s.reason}</span>}
      </p>
      {s.apply_status && (
        <p
          role={s.apply_status === "running" ? "status" : undefined}
          className={`text-xs ${s.apply_status === "failed" ? "text-red-600" : ""}`}
        >
          <strong className={s.apply_status === "running" ? "animate-pulse" : ""}>
            {APPLY_LABELS[s.apply_status]}
          </strong>
          {s.apply_note && <span> : {s.apply_note}</span>}
        </p>
      )}
      <p className="flex gap-3 text-xs">
        {s.can_apply && onApply && (s.apply_status === null || s.apply_status === "failed") && (
          <button type="button" className="font-semibold text-indigo-600 hover:underline" onClick={onApply}>
            {s.apply_status === "failed" ? "Relancer la mise à jour" : "Mettre à jour la leçon"}
          </button>
        )}
        {s.status === "failed" && onRetry && (
          <button type="button" className="text-indigo-600 hover:underline" onClick={onRetry}>
            Relancer la relecture
          </button>
        )}
        {s.status !== "pending" && s.apply_status !== "running" && onDelete && (
          <button type="button" className="text-zinc-500 hover:underline" onClick={onDelete}>
            Retirer
          </button>
        )}
      </p>
    </li>
  );
}
