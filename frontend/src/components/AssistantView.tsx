"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { api, type AIPick, type AssistantMessage, type MemoryNote } from "@/lib/api";
import { NOTE_LABELS } from "@/lib/profile";
import { useResource } from "@/lib/useResource";
import { AIPicker } from "./AIPicker";
import { buttonClass } from "./blocks/Feedback";
import { Markdown } from "./blocks/Markdown";
import { ErrorBox } from "./ErrorBox";

const QUICK = [
  "Fais le bilan de mes capacités",
  "Où est-ce que j'ai du mal à apprendre ?",
  "Que pourrais-je apprendre ensuite ?",
  "Comment mieux réviser ?",
];

type Entry = AssistantMessage & { remembered?: MemoryNote[] };

/** Assistant global : connaît le profil, les cours et les résultats de l'élève. */
export function AssistantView() {
  const {
    data: history,
    error: loadError,
    reload,
    setData,
  } = useResource(useCallback(() => api.assistantHistory() as Promise<Entry[]>, []));
  const [question, setQuestion] = useState("");
  const [pending, setPending] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  // IA choisie dans cette discussion (null : celle des réglages).
  const [ai, setAI] = useState<AIPick | null>(null);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    end.current?.scrollIntoView({ behavior: "smooth" });
  }, [history, pending]);

  const ask = async (content: string) => {
    content = content.trim();
    if (!content || pending || !history) return;
    setPending(content);
    setQuestion("");
    setError(null);
    try {
      const reply = await api.askAssistant(content, ai);
      const asked: Entry = {
        id: -reply.message.id,
        role: "user",
        content,
        created_at: reply.message.created_at,
      };
      setData([...history, asked, { ...reply.message, remembered: reply.remembered }]);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setQuestion(content);
    } finally {
      setPending(null);
    }
  };

  const clear = async () => {
    if (!window.confirm("Effacer la conversation ? Ce que l'assistant a retenu reste dans ton profil."))
      return;
    await api.clearAssistant();
    reload();
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    void ask(question);
  };

  return (
    <>
      <header className="grid gap-2">
        <h1 className="text-3xl font-bold tracking-tight">Assistant</h1>
        <p className="text-zinc-600 dark:text-zinc-400">
          Il connaît tes cours, tes résultats et ton{" "}
          <Link href="/profil" className="text-indigo-600 hover:underline">
            profil
          </Link>{" "}
          : bilan, difficultés, idées de sujets, méthode.
        </p>
        <AIPicker use="assistant" value={ai} onChange={setAI} disabled={Boolean(pending)} />
      </header>
      {loadError && <ErrorBox message={loadError} onRetry={reload} />}

      <div className="grid gap-3" data-testid="assistant-messages">
        {history?.length === 0 && !pending && (
          <div className="flex flex-wrap gap-2">
            {QUICK.map((q) => (
              <button
                key={q}
                type="button"
                onClick={() => void ask(q)}
                className="rounded-full border border-indigo-300 px-3 py-1.5 text-sm text-indigo-700 hover:bg-indigo-50 dark:border-indigo-800 dark:text-indigo-300 dark:hover:bg-indigo-950"
              >
                {q}
              </button>
            ))}
          </div>
        )}
        {history?.map((m) =>
          m.role === "user" ? (
            <p key={m.id} className="ml-12 rounded-lg bg-indigo-600 px-3 py-2 text-white">
              {m.content}
            </p>
          ) : (
            <div key={m.id} className="mr-6 grid gap-2 rounded-lg bg-zinc-100 px-4 py-3 dark:bg-zinc-900">
              <Markdown>{m.content}</Markdown>
              {m.remembered && m.remembered.length > 0 && (
                <ul className="text-xs text-zinc-500">
                  {m.remembered.map((n) => (
                    <li key={n.id}>
                      📝 Retenu ({NOTE_LABELS[n.kind].toLowerCase()}) : {n.text}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          ),
        )}
        {pending && (
          <>
            <p className="ml-12 rounded-lg bg-indigo-600 px-3 py-2 text-white">{pending}</p>
            <p className="text-sm text-zinc-500">L&apos;assistant réfléchit…</p>
          </>
        )}
        {error && <ErrorBox message={error} />}
        <div ref={end} />
      </div>

      <form onSubmit={submit} className="flex gap-2">
        <input
          aria-label="Ton message"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          maxLength={4000}
          placeholder="Ton message…"
          className="flex-1 input"
        />
        <button type="submit" className={buttonClass} disabled={Boolean(pending) || !question.trim()}>
          Envoyer
        </button>
      </form>
      {history && history.length > 0 && (
        <button type="button" onClick={clear} className="w-fit text-sm text-zinc-500 hover:underline">
          Effacer la conversation
        </button>
      )}
    </>
  );
}
