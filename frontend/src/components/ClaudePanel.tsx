"use client";

import { type ReactNode, useCallback, useRef, useState } from "react";
import { api, type ClaudeWriting, type Course } from "@/lib/api";
import { type AIAppId, appOf, CLAUDE_NEW_CHAT_URL, claudeMessage, shortName } from "@/lib/claudeApp";
import { usePolling, useResource } from "@/lib/useResource";
import { ConnectSteps, CopyLine } from "./ClaudeSteps";
import { CopyButton } from "./CopyButton";
import { ErrorBox } from "./ErrorBox";

/**
 * Cours écrit depuis l'app d'IA de l'élève (CLA-02) : comment la connecter, quoi lui dire, puis
 * l'avancement en direct. `ask` : demande précise à mettre dans le message (un niveau, une leçon).
 */
export function ClaudePanel({
  course,
  onChange,
  onProgress,
  ask,
}: {
  course: Pick<Course, "id" | "title" | "topic" | "status">;
  /** Le cours a changé de main ou s'est arrêté. */
  onChange: () => void;
  /** L'app a avancé (plan ou leçon écrits) : le cours est à relire. */
  onProgress: () => void;
  ask?: string;
}) {
  const [error, setError] = useState<string | null>(null);
  const [chosen, setChosen] = useState<AIAppId | null>(null);
  const seen = useRef<string | null>(null);
  const fetcher = useCallback(async () => {
    const state = await api.claudeWriting(course.id);
    const now = `${state.running}|${state.activity}|${state.written.length}`;
    if (seen.current !== null && seen.current !== now) onProgress();
    seen.current = now;
    return state;
  }, [course.id, onProgress]);
  const { data: state, error: loadError, reload } = useResource(fetcher);
  // Suivi tout le temps : l'écriture se lance ailleurs, dans la discussion avec l'app.
  usePolling(true, reload, 4000);

  const act = async (action: () => Promise<Course>) => {
    setError(null);
    try {
      await action();
      reload();
      onChange();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };
  const switchToMine = async () => {
    const changed = await api.setClaudeWriter(course.id, false);
    if (course.status === "ready") return changed;
    try {
      return await api.generateCourse(course.id);
    } catch (e) {
      // Aucune IA prête dans Réglages : le cours reste à l'app.
      await api.setClaudeWriter(course.id, true);
      throw e;
    }
  };
  const chooseMine = () => {
    if (window.confirm("Faire écrire la suite par les IA de tes Réglages ? Ce qui est déjà écrit reste."))
      void act(switchToMine);
  };

  if (!state)
    return loadError ? (
      <ErrorBox message={loadError} onRetry={reload} />
    ) : (
      <p className="text-zinc-500">Chargement…</p>
    );

  // La dernière app utilisée passe devant.
  const last = state.connections[0]?.client;
  const connected = last !== undefined;
  const app = chosen ?? appOf(last);
  const steps = <ConnectSteps url={state.url} app={app} onChoose={setChosen} />;
  return (
    <section className="card grid gap-5" aria-label="Écriture par ton app">
      {state.running ? (
        <Running state={state} onStop={() => void act(() => api.stopClaude(course.id))} />
      ) : (
        <>
          <div className="grid gap-1">
            <h2 className="text-2xl font-bold">
              {course.status === "ready" ? "La suite s'écrit dans ton app" : "Continue dans ton app d'IA"}
            </h2>
            <p className="text-sm text-zinc-600 dark:text-zinc-400">
              Elle écrit ce cours avec ton abonnement. Elle te demande combien de leçons tu veux, les relit,
              et elles arrivent ici au fur et à mesure.
            </p>
          </div>
          <Step
            number={1}
            done={connected}
            title={connected ? `${shortName(last)} : connecté` : "Connecte ton app"}
          >
            {connected ? (
              <details className="text-sm text-zinc-500">
                <summary className="cursor-pointer">Connecter une autre app ou un autre compte</summary>
                <div className="mt-3">{steps}</div>
              </details>
            ) : (
              steps
            )}
          </Step>
          <Step number={2} title="Demande-lui d'écrire">
            <div className="grid gap-3 text-sm">
              <p>Colle ce message dans une nouvelle discussion. Change-le comme tu veux.</p>
              <CopyLine text={claudeMessage(course, ask)} label="Message pour ton app" />
              {app === "claude" && (
                <CopyButton
                  text={claudeMessage(course, ask)}
                  label="Copier et ouvrir Claude ↗"
                  className={`btn w-fit ${connected ? "btn-rust" : "btn-ghost"}`}
                  onCopied={() => window.open(CLAUDE_NEW_CHAT_URL, "_blank", "noopener")}
                />
              )}
            </div>
          </Step>
        </>
      )}
      {(error ?? loadError) && <ErrorBox message={(error ?? loadError) as string} />}
      {!state.running && (
        <button type="button" onClick={chooseMine} className="w-fit text-sm text-zinc-500 hover:underline">
          Écrire plutôt avec les IA de mes Réglages
        </button>
      )}
    </section>
  );
}

function Step({
  number,
  title,
  done = false,
  children,
}: {
  number: number;
  title: string;
  done?: boolean;
  children: ReactNode;
}) {
  return (
    <div className="grid grid-cols-[2rem_minmax(0,1fr)] gap-x-3 gap-y-3">
      <span
        aria-hidden
        className={`grid size-8 place-items-center rounded-full text-sm font-bold ${
          done
            ? "bg-emerald-600 text-white"
            : "border-2 border-indigo-600 text-indigo-600 dark:border-indigo-300 dark:text-indigo-300"
        }`}
      >
        {done ? "✓" : number}
      </span>
      <h3 className="self-center font-sans text-base font-bold">{title}</h3>
      <div className="col-start-2 min-w-0">{children}</div>
    </div>
  );
}

function Running({ state, onStop }: { state: ClaudeWriting; onStop: () => void }) {
  return (
    <div className="grid gap-4">
      <div className="flex items-start gap-3" role="status">
        <span
          aria-hidden
          className="mt-1.5 size-4 shrink-0 animate-spin rounded-full border-2 border-indigo-600 border-t-transparent motion-reduce:animate-none"
        />
        <div className="grid gap-1">
          <h2 className="text-2xl font-bold">{state.app ?? "Ton app"} écrit ton cours</h2>
          <p className="text-zinc-600 dark:text-zinc-400">
            {state.activity ? `En ce moment : ${state.activity}.` : "Ça commence."}
            {state.wanted > 0 &&
              ` ${state.wanted} leçon${state.wanted > 1 ? "s" : ""} demandée${state.wanted > 1 ? "s" : ""}.`}
          </p>
        </div>
      </div>
      {state.written.length > 0 && (
        <ul className="grid gap-1 text-sm" aria-label="Déjà écrit">
          {state.written.map((title, i) => (
            <li key={`${i}-${title}`}>
              <span aria-hidden className="text-emerald-600">
                ✓
              </span>{" "}
              {title}
            </li>
          ))}
        </ul>
      )}
      <p className="text-sm text-zinc-500">
        Garde ta discussion ouverte dans l&apos;app : si elle s&apos;arrête, écris-lui « continue ».
      </p>
      <button type="button" className="btn btn-ghost btn-sm w-fit" onClick={onStop}>
        Arrêter l&apos;écriture
      </button>
    </div>
  );
}
