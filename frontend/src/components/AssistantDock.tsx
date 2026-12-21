"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { api, type AIPick, type AssistantMessage, type ChatReply, type MemoryNote } from "@/lib/api";
import { NOTE_LABELS } from "@/lib/profile";
import { useResource } from "@/lib/useResource";
import { AIPicker } from "./AIPicker";
import { buttonClass } from "./blocks/Feedback";
import { Markdown } from "./blocks/Markdown";
import { PaperCard } from "./PaperCard";
import { SourcesList } from "./SourcesList";

type Entry = Pick<AssistantMessage, "role" | "content"> & {
  key: string;
  sources?: ChatReply["sources"];
  papers?: ChatReply["papers"];
  remembered?: MemoryNote[];
};

/**
 * Bouton d'assistant en bas à droite de l'écran, qui ouvre une discussion :
 * - hors d'un cours : l'assistant global (profil, progression, bilan) ;
 * - dans un cours (`courseId`, et `lessonId` sur une leçon) : une discussion séparée, propre
 *   à ce cours, qui s'appuie sur la leçon et les documents du cours. Gardée d'une visite à l'autre.
 *
 * `raised` : remonte le bouton au-dessus de la barre d'onglets du téléphone.
 */
export function AssistantDock({
  courseId,
  lessonId,
  raised = false,
}: {
  courseId?: number;
  lessonId?: number;
  raised?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const inCourse = courseId !== undefined;
  const label = inCourse ? "Discussion du cours" : "Assistant";
  return (
    <>
      {!open && (
        <button
          type="button"
          onClick={() => setOpen(true)}
          className={`btn fixed right-5 z-20 rounded-full px-5 py-3 shadow-lg ${raised ? "bottom-24 md:bottom-6" : "bottom-6"}`}
          aria-label={inCourse ? "Ouvrir la discussion de ce cours" : "Ouvrir l'assistant"}
        >
          <span aria-hidden>💬</span>
          <span className="hidden sm:inline">{inCourse ? "Une question ?" : "Assistant"}</span>
        </button>
      )}
      {open && (
        <aside
          aria-label={label}
          className="fixed inset-x-0 bottom-0 z-30 flex h-[85vh] flex-col border-t border-zinc-200 bg-[var(--card)] shadow-2xl sm:inset-x-auto sm:right-5 sm:bottom-5 sm:h-[min(640px,85vh)] sm:w-[28rem] sm:rounded-2xl sm:border dark:border-zinc-800"
        >
          {/* Une clé par contexte : changer de cours repart de la bonne discussion. */}
          <Conversation
            key={courseId ?? "global"}
            courseId={courseId}
            lessonId={lessonId}
            label={label}
            onClose={() => setOpen(false)}
          />
        </aside>
      )}
    </>
  );
}

function Conversation({
  courseId,
  lessonId,
  label,
  onClose,
}: {
  courseId?: number;
  lessonId?: number;
  label: string;
  onClose: () => void;
}) {
  const inCourse = courseId !== undefined;
  const {
    data: history,
    error: loadError,
    reload,
    setData,
  } = useResource(
    useCallback(
      () =>
        api
          .assistantHistory(courseId)
          .then((list): Entry[] => list.map((m) => ({ key: `m${m.id}`, role: m.role, content: m.content }))),
      [courseId],
    ),
  );
  const [question, setQuestion] = useState("");
  const [pending, setPending] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  // IA choisie dans cette discussion (null : celle des réglages).
  const [ai, setAI] = useState<AIPick | null>(null);
  const end = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);

  // Panneau ouvert : on peut taper sa question tout de suite.
  useEffect(() => {
    input.current?.focus();
  }, []);

  useEffect(() => {
    end.current?.scrollIntoView({ behavior: "smooth" });
  }, [history, pending]);

  const ask = async (e: FormEvent) => {
    e.preventDefault();
    const content = question.trim();
    if (!content || pending || !history) return;
    setPending(content);
    setQuestion("");
    setError(null);
    const asked: Entry = { key: `q${history.length}`, role: "user", content };
    try {
      let answer: Entry;
      if (inCourse) {
        // Le tuteur reçoit les derniers échanges du cours et garde celui-ci côté serveur.
        const recent = [...history, asked].slice(-20).map(({ role, content }) => ({ role, content }));
        const reply = await api.chat(recent, { courseId, lessonId }, ai);
        answer = {
          key: `a${history.length}`,
          role: "assistant",
          content: reply.answer,
          sources: reply.sources,
          papers: reply.papers,
        };
      } else {
        const reply = await api.askAssistant(content, ai);
        answer = {
          key: `m${reply.message.id}`,
          role: "assistant",
          content: reply.message.content,
          remembered: reply.remembered,
        };
      }
      setData([...history, asked, answer]);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setQuestion(content);
    } finally {
      setPending(null);
    }
  };

  const clear = async () => {
    if (!window.confirm("Effacer cette discussion ?")) return;
    await api.clearAssistant(courseId);
    reload();
  };

  return (
    <>
      <header className="flex items-center gap-3 border-b border-zinc-200 px-5 py-3 dark:border-zinc-800">
        <span className="font-display text-lg font-bold text-[var(--heading)]">{label}</span>
        {!inCourse && (
          <Link href="/assistant" className="text-sm text-zinc-500 hover:underline" onClick={onClose}>
            Plein écran
          </Link>
        )}
        {history && history.length > 0 && (
          <button type="button" onClick={clear} className="text-sm text-zinc-500 hover:underline">
            Effacer
          </button>
        )}
        <button
          type="button"
          onClick={onClose}
          className="ml-auto rounded-full px-2 text-lg text-zinc-500"
          aria-label="Fermer"
        >
          ✕
        </button>
      </header>
      <AIPicker
        use="assistant"
        value={ai}
        onChange={setAI}
        disabled={Boolean(pending)}
        className="border-b border-zinc-200 px-5 py-2 dark:border-zinc-800"
      />
      <div className="grid flex-1 content-start gap-3 overflow-y-auto p-5" data-testid="dock-messages">
        {loadError && <p className="text-sm text-red-600">{loadError}</p>}
        {history?.length === 0 && !pending && (
          <p className="text-sm text-zinc-500">
            {inCourse
              ? "Une notion pas claire, un exemple en plus, un papier à lire ? Cette discussion est propre à ce cours : je m'appuie sur ses leçons et ses documents."
              : "Bilan de tes capacités, ce qui résiste, quoi apprendre ensuite, comment réviser : je connais tes cours et ton profil."}
          </p>
        )}
        {history?.map((entry) => (
          <Bubble key={entry.key} entry={entry} />
        ))}
        {pending && (
          <>
            <Bubble entry={{ key: "pending", role: "user", content: pending }} />
            <p className="text-sm text-zinc-500">Je réfléchis…</p>
          </>
        )}
        {error && <p className="text-sm text-red-600">{error}</p>}
        <div ref={end} />
      </div>
      <form onSubmit={ask} className="flex gap-2 border-t border-zinc-200 p-3 dark:border-zinc-800">
        <input
          ref={input}
          aria-label="Ton message"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          maxLength={4000}
          placeholder={inCourse ? "Ta question sur ce cours…" : "Ton message…"}
          className="input min-w-0 flex-1 text-sm"
        />
        <button type="submit" className={buttonClass} disabled={Boolean(pending) || !question.trim()}>
          Envoyer
        </button>
      </form>
    </>
  );
}

function Bubble({ entry }: { entry: Entry }) {
  if (entry.role === "user") {
    return <p className="ml-10 rounded-2xl bg-indigo-600 px-4 py-2 text-sm text-white">{entry.content}</p>;
  }
  return (
    <div className="mr-4 grid gap-2 rounded-2xl bg-zinc-100 px-4 py-3 text-sm dark:bg-zinc-800">
      <Markdown>{entry.content}</Markdown>
      {entry.papers && entry.papers.length > 0 && (
        <ul className="grid gap-2" aria-label="Papiers proposés">
          {entry.papers.map((p) => (
            <PaperCard key={p.url} paper={p} />
          ))}
        </ul>
      )}
      {entry.sources && entry.sources.length > 0 && (
        <details>
          <summary className="cursor-pointer text-xs text-zinc-500">Sources ({entry.sources.length})</summary>
          <div className="mt-2">
            <SourcesList sources={entry.sources} numbered />
          </div>
        </details>
      )}
      {entry.remembered && entry.remembered.length > 0 && (
        <ul className="text-xs text-zinc-500">
          {entry.remembered.map((n) => (
            <li key={n.id}>
              📝 Retenu ({NOTE_LABELS[n.kind].toLowerCase()}) : {n.text}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
