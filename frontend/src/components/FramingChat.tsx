"use client";

import { useState } from "react";
import { api, type FramingMessage, type FramingTurn } from "@/lib/api";
import { buttonClass } from "./blocks/Feedback";
import { ErrorBox } from "./ErrorBox";

/**
 * Discussion de cadrage : l'IA pose quelques questions (avec des réponses proposées), puis
 * rédige un résumé de ce que le cours doit couvrir. Avant la création, ou pour régénérer un
 * cours existant (`courseId`) : l'élève écrit alors en premier, et l'IA, qui voit le plan
 * actuel, lui répond. Rien n'est enregistré côté serveur : toute la discussion est renvoyée à
 * chaque tour. L'IA lit les sources fournies (`documentIds` avant la création ; celles du cours
 * pour une régénération).
 */
export function FramingChat({
  topic,
  courseId,
  documentIds = [],
  disabled,
  onReady,
  onClose,
}: {
  topic: string;
  courseId?: number;
  documentIds?: number[];
  disabled?: boolean;
  onReady: (turn: FramingTurn) => void;
  /** Absent : pas de bouton « Fermer » (la discussion est dans un panneau qui se ferme). */
  onClose?: () => void;
}) {
  const [messages, setMessages] = useState<FramingMessage[]>([]);
  const [choices, setChoices] = useState<string[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const [retry, setRetry] = useState<{ messages: FramingMessage[]; finish: boolean } | null>(null);

  const ask = async (history: FramingMessage[], finish = false) => {
    setBusy(true);
    setError(null);
    setChoices([]);
    try {
      const turn =
        courseId === undefined
          ? await api.frameCourse(topic.trim(), history, finish, documentIds)
          : await api.reframeCourse(courseId, history, finish);
      setMessages([...history, { role: "assistant", content: turn.reply }]);
      setRetry(null);
      if (turn.ready) {
        setDone(true);
        onReady(turn);
      } else {
        setChoices(turn.choices);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setRetry({ messages: history, finish });
    } finally {
      setBusy(false);
    }
  };

  const started = messages.length > 0 || busy || error !== null;
  const answer = (text: string) => {
    const content = text.trim();
    if (!content || busy) return;
    setDraft("");
    const history: FramingMessage[] = [...messages, { role: "user", content }];
    setMessages(history);
    void ask(history);
  };

  return (
    <div
      className="grid gap-3 rounded-lg border border-indigo-200 bg-indigo-50/50 p-3 text-sm dark:border-indigo-900 dark:bg-indigo-950/30"
      aria-label="Discussion de cadrage"
    >
      <div className="flex items-center justify-between gap-2">
        <p className="font-medium">
          {courseId === undefined
            ? "💬 Préciser ce que tu veux apprendre"
            : "💬 Dis à l'IA ce que tu veux changer"}
        </p>
        {onClose && (
          <button type="button" onClick={onClose} className="text-zinc-500 hover:underline">
            Fermer
          </button>
        )}
      </div>
      {!started && courseId !== undefined && (
        <div className="grid gap-2">
          <textarea
            aria-label="Ce que tu veux changer"
            placeholder="Ex. : trop de théorie au niveau 2, je voudrais plus de projets, et garder la partie sur les réseaux."
            value={draft}
            maxLength={2000}
            rows={4}
            disabled={disabled}
            onChange={(e) => setDraft(e.target.value)}
            className="input"
          />
          <p className="text-zinc-600 dark:text-zinc-400">
            Ce qui te déplaît, ce qui manque, ce qu&apos;il faut garder. L&apos;IA voit le plan actuel et les
            sources, te répond, et tu relis son résumé avant de régénérer.
          </p>
          <button
            type="button"
            className={`${buttonClass} w-fit`}
            disabled={disabled || !draft.trim()}
            onClick={() => answer(draft)}
          >
            Envoyer à l&apos;IA
          </button>
        </div>
      )}
      {!started && courseId === undefined && (
        <div className="grid gap-2">
          <p className="text-zinc-600 dark:text-zinc-400">
            {`Quelques questions rapides (5 au plus) pour que le cours parte dans la bonne direction, surtout si le sujet est large. ${
              documentIds.length
                ? `L'IA lit d'abord ${documentIds.length > 1 ? `les ${documentIds.length} sources choisies` : "la source choisie"}.`
                : "Si le cours doit suivre tes documents ou des pages web, choisis-les d'abord plus bas : l'IA les lira."
            } Tu pourras modifier le résumé avant de créer le cours.`}
          </p>
          <button
            type="button"
            className={`${buttonClass} w-fit`}
            disabled={disabled || topic.trim().length < 2}
            onClick={() => void ask([])}
          >
            Commencer
          </button>
        </div>
      )}
      {messages.length > 0 && (
        <ol className="grid gap-2">
          {messages.map((m, i) => (
            <li
              key={i}
              className={
                m.role === "user"
                  ? "ml-8 justify-self-end rounded-lg bg-indigo-600 px-3 py-2 text-white"
                  : "mr-8 rounded-lg bg-white px-3 py-2 dark:bg-zinc-900"
              }
            >
              <span className="sr-only">{m.role === "user" ? "Toi : " : "IA : "}</span>
              {m.content}
            </li>
          ))}
        </ol>
      )}
      {busy && <p className="text-zinc-500">✨ L&apos;IA réfléchit…</p>}
      {error && (
        <ErrorBox
          message={error}
          onRetry={retry ? () => void ask(retry.messages, retry.finish) : undefined}
        />
      )}
      {started && !done && !busy && !error && (
        <>
          {choices.length > 0 && (
            <div className="flex flex-wrap gap-2">
              {choices.map((c) => (
                <button
                  key={c}
                  type="button"
                  disabled={disabled}
                  onClick={() => answer(c)}
                  className="rounded-full border border-indigo-300 bg-white px-3 py-1 hover:border-indigo-500 dark:border-indigo-800 dark:bg-zinc-900"
                >
                  {c}
                </button>
              ))}
            </div>
          )}
          <div className="flex flex-wrap gap-2">
            <input
              aria-label="Ta réponse"
              placeholder="Ta réponse…"
              value={draft}
              maxLength={2000}
              disabled={disabled}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => {
                // Entrée envoie la réponse sans soumettre le formulaire de création.
                if (e.key === "Enter") {
                  e.preventDefault();
                  answer(draft);
                }
              }}
              className="min-w-0 flex-1 input"
            />
            <button
              type="button"
              className={buttonClass}
              disabled={disabled || !draft.trim()}
              onClick={() => answer(draft)}
            >
              Envoyer
            </button>
            <button
              type="button"
              disabled={disabled || !messages.some((m) => m.role === "user")}
              title="Écris d'abord au moins un message"
              onClick={() => void ask(messages, true)}
              className="rounded-lg border border-zinc-300 px-3 py-2 hover:border-indigo-400 dark:border-zinc-700"
            >
              Terminer et résumer
            </button>
          </div>
        </>
      )}
      {done && (
        <button
          type="button"
          className="w-fit text-indigo-600 hover:underline"
          disabled={disabled}
          onClick={() => {
            setMessages([]);
            setDone(false);
            setChoices([]);
          }}
        >
          Recommencer la discussion
        </button>
      )}
    </div>
  );
}
