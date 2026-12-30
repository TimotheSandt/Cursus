"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import {
  bankCost,
  bankCounts,
  type BankJob,
  type BankKind,
  bankTarget,
  type CultureTheme,
  type QuizRequest,
} from "@/lib/culture";
import { usePolling, useResource } from "@/lib/useResource";

const KINDS: { value: BankKind; label: string }[] = [
  { value: "general", label: "Tous les thèmes" },
  { value: "theme", label: "Un thème" },
  { value: "subject", label: "Un sujet précis" },
];

/** Ajoute des questions à la banque commune : général, thème ou sujet précis (CUL-15). */
export function QuestionBank({
  themes,
  hasAi,
  disabled,
  onChange,
  onPlay,
}: {
  themes: CultureTheme[];
  hasAi: boolean;
  /** Une partie se prépare : on ne peut pas en lancer une autre. */
  disabled: boolean;
  onChange: () => void;
  onPlay: (request: QuizRequest) => void;
}) {
  const { data, reload, setData } = useResource(useCallback(() => api.getBank(), []));
  const [open, setOpen] = useState(false);
  const [kind, setKind] = useState<BankKind>("general");
  const [theme, setTheme] = useState(themes[0]?.code ?? "");
  const [subject, setSubject] = useState("");
  const [count, setCount] = useState(12);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const job = data?.job ?? null;
  const running = job?.status === "running";
  usePolling(running, reload);

  // Fini pendant qu'on regarde : les compteurs de la page changent.
  const wasRunning = useRef(false);
  useEffect(() => {
    if (wasRunning.current && !running) onChange();
    wasRunning.current = running;
  }, [running, onChange]);

  const act = async (action: () => Promise<BankJob | null>) => {
    setBusy(true);
    setError(null);
    try {
      const next = await action();
      setData((d) => ({ options: d?.options ?? [], job: next }));
      return true;
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      return false;
    } finally {
      setBusy(false);
    }
  };

  const total = themes.reduce((n, t) => n + t.available, 0);
  const options = data?.options ?? [];
  const chosen = options.find((o) => o.count === count);
  const ready = kind !== "subject" || subject.trim().length >= 2;

  return (
    <section className="card grid gap-4" aria-labelledby="banque">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="grid min-w-0 flex-1 basis-72 gap-1">
          <h2 id="banque" className="text-2xl font-bold">
            🗃️ Banque de questions
          </h2>
          <p className="text-zinc-600 dark:text-zinc-300">
            {total} question{total > 1 ? "s" : ""} générale{total > 1 ? "s" : ""}, communes à tous les
            joueurs. Plus il y en a, moins le défi du jour se répète.
          </p>
        </div>
        {hasAi && !running && !open && (
          <button type="button" className="btn" onClick={() => setOpen(true)}>
            Ajouter des questions
          </button>
        )}
      </div>

      {!hasAi && (
        <p className="text-sm text-zinc-500">
          Il faut une IA pour écrire des questions.{" "}
          <Link href="/settings" className="underline">
            Ajouter une IA
          </Link>
        </p>
      )}

      {job && running && (
        <div className="panel-ok grid gap-2" role="status">
          <p>
            <strong>
              {job.step === "search"
                ? `Recherche de questions déjà écrites pour ${bankTarget(job)}…`
                : `Écriture et vérification pour ${bankTarget(job)}…`}
            </strong>{" "}
            {(job.reused > 0 || job.added > 0) && `Déjà ${bankCounts(job)}. `}
            Tu peux quitter cette page, le travail continue.
          </p>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              disabled={busy}
              onClick={() => act(() => api.stopBank())}
            >
              ⏹ Arrêter
            </button>
            <span className="text-sm">Les questions déjà ajoutées restent.</span>
          </div>
        </div>
      )}

      {job && !running && (
        <div className="grid gap-2 rounded-lg border border-zinc-300 p-3 dark:border-zinc-700" role="status">
          <p>
            <strong>
              {{ done: "Terminé", stopped: "Arrêté", failed: "Interrompu" }[job.status as "done"]} pour{" "}
              {bankTarget(job)} :
            </strong>{" "}
            {bankCounts(job)}.{job.sources.length > 0 && ` Reprises de : ${job.sources.join(", ")}.`}
          </p>
          {job.error && (
            <p role="alert" className="text-sm text-red-600 dark:text-red-400">
              {job.error}
            </p>
          )}
          <div className="flex flex-wrap gap-2">
            {job.kind === "subject" && job.reused + job.added >= 10 && (
              <button
                type="button"
                className="btn btn-sm"
                disabled={disabled}
                onClick={() => onPlay({ kind: "subject", subject: job.subject })}
              >
                Jouer
              </button>
            )}
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              disabled={busy}
              onClick={() => act(() => api.dismissBankReport().then(() => null))}
            >
              OK
            </button>
          </div>
        </div>
      )}

      {hasAi && open && !running && (
        <form
          className="grid gap-4 border-t border-zinc-200 pt-4 dark:border-zinc-800"
          onSubmit={async (e) => {
            e.preventDefault();
            const started = await act(() =>
              api.fillBank({
                kind,
                count,
                ...(kind === "theme" && { theme }),
                ...(kind === "subject" && { subject: subject.trim() }),
              }),
            );
            if (started) {
              setOpen(false);
              setSubject("");
            }
          }}
        >
          <fieldset className="flex flex-wrap gap-x-5 gap-y-2">
            <legend className="mb-1 font-semibold">Des questions sur</legend>
            {KINDS.map((k) => (
              <label key={k.value} className="flex items-center gap-2">
                <input
                  type="radio"
                  name="bank-kind"
                  checked={kind === k.value}
                  onChange={() => setKind(k.value)}
                />
                {k.label}
              </label>
            ))}
          </fieldset>

          {kind === "theme" && (
            <select
              className="input"
              value={theme}
              onChange={(e) => setTheme(e.target.value)}
              aria-label="Thème"
            >
              {themes.map((t) => (
                <option key={t.code} value={t.code}>
                  {t.icon} {t.label} ({t.available})
                </option>
              ))}
            </select>
          )}
          {kind === "subject" && (
            <div className="grid gap-1">
              <input
                className="input"
                value={subject}
                maxLength={120}
                onChange={(e) => setSubject(e.target.value)}
                placeholder="Les volcans, la Rome antique, les échecs…"
                aria-label="Sujet des questions"
              />
              <p className="text-sm text-zinc-500">
                L&apos;IA cherche d&apos;abord les questions déjà écrites sur des sujets proches, puis écrit
                seulement ce qui manque.
              </p>
            </div>
          )}

          <fieldset className="flex flex-wrap gap-x-5 gap-y-2">
            <legend className="mb-1 font-semibold">Combien</legend>
            {options.map((o) => (
              <label key={o.count} className="flex items-center gap-2">
                <input
                  type="radio"
                  name="bank-count"
                  checked={count === o.count}
                  onChange={() => setCount(o.count)}
                />
                {o.count}
              </label>
            ))}
          </fieldset>

          <div className="flex flex-wrap items-center gap-3">
            <button type="submit" className="btn" disabled={busy || !ready}>
              {busy ? "Lancement…" : "Lancer"}
            </button>
            <button type="button" className="btn btn-ghost" onClick={() => setOpen(false)}>
              Annuler
            </button>
            {chosen && (
              <p className="text-sm text-zinc-500">
                Avec ton IA : {bankCost(chosen)}. Les questions douteuses sont écartées, il peut donc y en
                avoir un peu moins.
              </p>
            )}
          </div>
        </form>
      )}
      {error && (
        <p role="alert" className="text-sm text-red-600 dark:text-red-400">
          {error}
        </p>
      )}
    </section>
  );
}
