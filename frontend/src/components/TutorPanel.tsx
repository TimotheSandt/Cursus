"use client";

import { useEffect, useRef, useState } from "react";
import { api, type ChatMessage, type ChatReply } from "@/lib/api";
import { buttonClass } from "./blocks/Feedback";
import { Markdown } from "./blocks/Markdown";
import { PaperCard } from "./PaperCard";
import { SourcesList } from "./SourcesList";

type Entry = ChatMessage & { sources?: ChatReply["sources"]; papers?: ChatReply["papers"] };

/** Tuteur IA : questions libres sur la leçon en cours et les documents du cours. */
export function TutorPanel({ lessonId, courseId }: { lessonId?: number; courseId?: number }) {
  const [open, setOpen] = useState(false);
  const [entries, setEntries] = useState<Entry[]>([]);
  const [question, setQuestion] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    end.current?.scrollIntoView({ behavior: "smooth" });
  }, [entries, pending]);

  const send = async (e: React.FormEvent) => {
    e.preventDefault();
    const content = question.trim();
    if (!content || pending) return;
    const next: Entry[] = [...entries, { role: "user", content }];
    setEntries(next);
    setQuestion("");
    setPending(true);
    setError(null);
    try {
      const reply = await api.chat(
        next.map(({ role, content }) => ({ role, content })),
        { lessonId, courseId },
      );
      setEntries([
        ...next,
        {
          role: "assistant",
          content: reply.answer,
          sources: reply.sources,
          papers: reply.papers,
        },
      ]);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setPending(false);
    }
  };

  if (!open) {
    return (
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="fixed bottom-6 right-6 z-20 rounded-full bg-indigo-600 px-5 py-3 font-medium text-white shadow-lg hover:bg-indigo-500"
      >
        💬 Poser une question
      </button>
    );
  }

  return (
    <aside
      aria-label="Tuteur"
      className="fixed inset-x-0 bottom-0 z-20 flex max-h-[80vh] flex-col border-t border-zinc-200 bg-white shadow-2xl sm:inset-x-auto sm:right-6 sm:bottom-6 sm:w-[26rem] sm:rounded-xl sm:border dark:border-zinc-800 dark:bg-zinc-950"
    >
      <header className="flex items-center gap-2 border-b border-zinc-200 px-4 py-3 dark:border-zinc-800">
        <span className="font-semibold">Tuteur</span>
        <button
          type="button"
          onClick={() => setOpen(false)}
          className="ml-auto text-zinc-500"
          aria-label="Fermer"
        >
          ✕
        </button>
      </header>
      <div className="grid flex-1 content-start gap-3 overflow-y-auto p-4" data-testid="tutor-messages">
        {entries.length === 0 && (
          <p className="text-sm text-zinc-500">
            Une notion pas claire ? Un exemple en plus ? Un papier scientifique à lire ? Demande-moi, je
            m&apos;appuie sur la leçon et tes documents.
          </p>
        )}
        {entries.map((entry, i) =>
          entry.role === "user" ? (
            <p key={i} className="ml-8 rounded-lg bg-indigo-600 px-3 py-2 text-sm text-white">
              {entry.content}
            </p>
          ) : (
            <div
              key={i}
              className="mr-4 grid gap-2 rounded-lg bg-zinc-100 px-3 py-2 text-sm dark:bg-zinc-900"
            >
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
                  <summary className="cursor-pointer text-xs text-zinc-500">
                    Sources ({entry.sources.length})
                  </summary>
                  <div className="mt-2">
                    <SourcesList sources={entry.sources} numbered />
                  </div>
                </details>
              )}
            </div>
          ),
        )}
        {pending && <p className="text-sm text-zinc-500">Le tuteur réfléchit…</p>}
        {error && <p className="text-sm text-red-600">{error}</p>}
        <div ref={end} />
      </div>
      <form onSubmit={send} className="flex gap-2 border-t border-zinc-200 p-3 dark:border-zinc-800">
        <input
          aria-label="Ta question"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ta question…"
          className="flex-1 rounded-lg border-2 border-zinc-300 bg-transparent px-3 py-2 text-sm dark:border-zinc-700"
        />
        <button type="submit" className={buttonClass} disabled={pending || !question.trim()}>
          Envoyer
        </button>
      </form>
    </aside>
  );
}
