"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, type AIShare, type AIShares, type AppSettings } from "@/lib/api";
import { connectionName } from "@/lib/aiRoles";
import { formatUsd } from "@/lib/costs";
import { limitText, parseLimit, shareStatus, spentLine, usedPercent } from "@/lib/shares";
import { useResource } from "@/lib/useResource";
import { ErrorBox } from "./ErrorBox";
import { field, secondaryButton } from "./RolesForm";

const message = (e: unknown) => (e instanceof Error ? e.message : String(e));

/** Prêter une de ses clés à un ami avec une limite par mois, et voir les IA qu'on nous prête. */
export function AISharesSection({
  settings,
  onChange,
}: {
  settings: AppSettings;
  /** Les connexions du compte ont changé (partage accepté ou arrêté). */
  onChange: () => void;
}) {
  const { data, error, reload, setData } = useResource(useCallback(() => api.getShares(), []));
  const [failure, setFailure] = useState<string | null>(null);

  /** Lance une action ; false si elle a échoué (message affiché en haut). */
  const run = async (action: () => Promise<AIShares>) => {
    setFailure(null);
    try {
      setData(await action());
      onChange();
      return true;
    } catch (e) {
      setFailure(message(e));
      reload();
      return false;
    }
  };

  return (
    <>
      <p className="text-sm text-zinc-500">
        Prête une de tes clés API à un ami, avec une limite par mois. Il s&apos;en sert dans Cursus sans
        jamais voir la clé, et c&apos;est toi qui paies ton fournisseur. L&apos;abonnement Claude ne se prête
        pas : Anthropic le réserve à son titulaire.
      </p>
      {(failure ?? error) && (
        <ErrorBox message={(failure ?? error)!} onRetry={failure ? undefined : reload} />
      )}
      {data && (
        <>
          {data.received.length > 0 && (
            <div className="grid gap-3">
              <h3 className="font-medium">On te prête</h3>
              {data.received.map((s) => (
                <ReceivedShare key={s.id} share={s} run={run} />
              ))}
            </div>
          )}
          {data.given.length > 0 && (
            <div className="grid gap-3">
              <h3 className="font-medium">Tu prêtes</h3>
              {data.given.map((s) => (
                <GivenShare key={`${s.id}/${s.limit_usd}`} share={s} run={run} />
              ))}
            </div>
          )}
          <NewShare settings={settings} run={run} />
        </>
      )}
    </>
  );
}

type Run = (action: () => Promise<AIShares>) => Promise<boolean>;

function ShareCard({
  share,
  title,
  children,
}: {
  share: AIShare;
  title: React.ReactNode;
  children: React.ReactNode;
}) {
  const status = shareStatus(share);
  return (
    <article className="grid gap-3 rounded-2xl border border-zinc-200 bg-[var(--card)] p-4 dark:border-zinc-800">
      <div className="flex items-start justify-between gap-3">
        <p className="min-w-0 break-words">{title}</p>
        <span className={`tag shrink-0 ${status.ok ? "tag-moss" : "tag-sun"}`}>{status.label}</span>
      </div>
      {share.accepted && (
        <div className="grid gap-1">
          <div
            role="progressbar"
            aria-label="Limite du mois"
            aria-valuenow={usedPercent(share)}
            aria-valuemin={0}
            aria-valuemax={100}
            className="h-2 overflow-hidden rounded-full bg-zinc-200 dark:bg-zinc-800"
          >
            <div className="h-full bg-indigo-600" style={{ width: `${usedPercent(share)}%` }} />
          </div>
          <p className="text-sm text-zinc-500">{spentLine(share)}</p>
        </div>
      )}
      <div className="flex flex-wrap items-end gap-2">{children}</div>
    </article>
  );
}

function GivenShare({ share, run }: { share: AIShare; run: Run }) {
  const [limit, setLimit] = useState(limitText(share.limit_usd));
  const [busy, setBusy] = useState(false);
  const value = parseLimit(limit);
  const act = async (action: () => Promise<AIShares>) => {
    setBusy(true);
    await run(action);
    setBusy(false);
  };
  return (
    <ShareCard
      share={share}
      title={
        <>
          <strong>{share.connection}</strong> à <strong>{share.username}</strong>
        </>
      }
    >
      <form
        className="flex flex-wrap items-end gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (value !== null)
            void act(() => api.changeShare(share.id, { limit_usd: value, paused: share.paused }));
        }}
      >
        <LimitField id={`limite-${share.id}`} value={limit} onChange={setLimit} />
        {value !== share.limit_usd && (
          <button type="submit" className="btn btn-sm" disabled={busy || value === null}>
            Enregistrer
          </button>
        )}
      </form>
      <span className="ml-auto flex gap-2">
        {share.accepted && (
          <button
            type="button"
            disabled={busy}
            className={secondaryButton}
            onClick={() =>
              act(() => api.changeShare(share.id, { limit_usd: share.limit_usd, paused: !share.paused }))
            }
          >
            {share.paused ? "Reprendre" : "Mettre en pause"}
          </button>
        )}
        <button
          type="button"
          disabled={busy}
          className={`${secondaryButton} text-red-600`}
          onClick={() => act(() => api.stopShare(share.id))}
        >
          {share.accepted ? "Arrêter" : "Annuler"}
        </button>
      </span>
    </ShareCard>
  );
}

function ReceivedShare({ share, run }: { share: AIShare; run: Run }) {
  const [busy, setBusy] = useState(false);
  const act = async (action: () => Promise<AIShares>) => {
    setBusy(true);
    await run(action);
    setBusy(false);
  };
  return (
    <ShareCard
      share={share}
      title={
        share.accepted ? (
          <>
            <strong>{share.connection}</strong> de <strong>{share.username}</strong>
          </>
        ) : (
          <>
            <strong>{share.username}</strong> te prête son IA <strong>{share.connection}</strong>,
            jusqu&apos;à {formatUsd(share.limit_usd)} par mois
          </>
        )
      }
    >
      <p className="basis-full text-sm text-zinc-500">
        {share.accepted
          ? "Choisis cette IA plus haut, dans « Tes IA »."
          : `Tes demandes et tes documents passeront par le compte de ${share.username} chez ce fournisseur, qui pourrait y avoir accès. Dans Cursus, ${share.username} ne voit que ce que tu dépenses.`}
      </p>
      {!share.accepted && (
        <button
          type="button"
          disabled={busy}
          className="btn btn-sm"
          onClick={() => act(() => api.acceptShare(share.id))}
        >
          Accepter
        </button>
      )}
      <button
        type="button"
        disabled={busy}
        className={secondaryButton}
        onClick={() => act(() => api.stopShare(share.id))}
      >
        {share.accepted ? "Ne plus l'utiliser" : "Refuser"}
      </button>
    </ShareCard>
  );
}

function LimitField({
  id,
  value,
  onChange,
}: {
  id: string;
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <label className="grid gap-1 text-sm" htmlFor={id}>
      Limite par mois ($)
      <input
        id={id}
        inputMode="decimal"
        autoComplete="off"
        value={value}
        aria-invalid={parseLimit(value) === null}
        onChange={(e) => onChange(e.target.value)}
        className={`${field} max-w-28`}
      />
    </label>
  );
}

function NewShare({ settings, run }: { settings: AppSettings; run: Run }) {
  const shareable = new Set(settings.kinds.filter((k) => k.shareable).map((k) => k.name));
  const choices = settings.connections.filter((c) => !c.shared_by && c.complete && shareable.has(c.kind));
  const [chosen, setChosen] = useState("");
  const [name, setName] = useState("");
  const [limit, setLimit] = useState("5");
  const [busy, setBusy] = useState(false);
  // Résultats de la dernière recherche, avec le texte cherché.
  const [found, setFound] = useState<{ query: string; names: string[] } | null>(null);
  const typed = name.trim();
  const value = parseLimit(limit);
  const connection = choices.find((c) => String(c.id) === chosen) ?? choices[0];

  useEffect(() => {
    if (typed.length < 2) return;
    let stopped = false;
    const timer = setTimeout(() => {
      api.searchPlayers(typed).then(
        (names) => !stopped && setFound({ query: typed, names }),
        () => {}, // simple aide à la saisie : l'envoi dira ce qui ne va pas
      );
    }, 250);
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [typed]);

  if (!connection)
    return (
      <p className="text-sm text-zinc-500">
        Pour prêter une IA, ajoute d&apos;abord une connexion avec une clé API (Gemini, Claude, OpenAI,
        Mistral…) dans « Tes connexions ».
      </p>
    );

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!typed || value === null) return;
    setBusy(true);
    const ok = await run(() =>
      api.createShare({ connection_id: connection.id, username: typed, limit_usd: value }),
    );
    if (ok) setName("");
    setBusy(false);
  };
  const others = found?.query === typed ? found.names.filter((n) => n !== typed) : [];

  return (
    <form
      onSubmit={submit}
      aria-label="Prêter une IA"
      className="grid gap-3 rounded-2xl border border-dashed border-zinc-300 p-4 dark:border-zinc-700"
    >
      <div className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto]">
        <label className="grid content-start gap-1 text-sm" htmlFor="partage-ia">
          IA à prêter
          <select
            id="partage-ia"
            value={connection.id}
            onChange={(e) => setChosen(e.target.value)}
            className={field}
          >
            {choices.map((c) => (
              <option key={c.id} value={c.id}>
                {connectionName(c, settings)}
              </option>
            ))}
          </select>
        </label>
        <div className="grid content-start gap-1 text-sm">
          <label htmlFor="partage-pseudo">Pseudo de ton ami</label>
          <input
            id="partage-pseudo"
            value={name}
            maxLength={20}
            autoCapitalize="none"
            autoComplete="off"
            spellCheck={false}
            onChange={(e) => setName(e.target.value)}
            className={field}
          />
          {typed.length >= 2 && others.length > 0 && (
            <div className="flex flex-wrap gap-1 pt-1" role="status">
              {others.slice(0, 5).map((n) => (
                <button key={n} type="button" className="chip" onClick={() => setName(n)}>
                  {n}
                </button>
              ))}
            </div>
          )}
        </div>
        <LimitField id="partage-limite" value={limit} onChange={setLimit} />
      </div>
      {connection.kind === "gemini" && (
        <p className="text-sm text-zinc-500">
          Gemini : Google demande d&apos;avoir 18 ans, et une clé avec facturation activée (pas la clé
          gratuite) si ton ami est en Europe, en Suisse ou au Royaume-Uni.
        </p>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" className="btn btn-sm" disabled={busy || !typed || value === null}>
          Prêter cette IA
        </button>
        <p className="text-sm text-zinc-500">
          La limite se remet à zéro le 1er du mois. Un appel déjà lancé peut la dépasser un peu.
        </p>
      </div>
    </form>
  );
}

/** IA qu'un ami propose de prêter, sur l'accueil (rien s'il n'y en a pas). */
export function PendingShares() {
  const { data, setData } = useResource(useCallback(() => api.getShares(), []));
  const [error, setError] = useState<string | null>(null);
  const waiting = data?.received.filter((s) => !s.accepted) ?? [];
  if (waiting.length === 0 && !error) return null;
  const run = async (action: () => Promise<AIShares>) => {
    setError(null);
    try {
      setData(await action());
      return true;
    } catch (e) {
      setError(message(e));
      return false;
    }
  };
  return (
    <section className="grid gap-3" aria-label="IA qu'on te prête">
      {error && <ErrorBox message={error} />}
      {waiting.map((s) => (
        <ReceivedShare key={s.id} share={s} run={run} />
      ))}
    </section>
  );
}
