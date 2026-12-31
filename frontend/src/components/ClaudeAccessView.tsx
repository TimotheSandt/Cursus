"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useCallback, useState } from "react";
import { api, type AskingApp, type ClaudeAccessRequest } from "@/lib/api";
import { accessRequest } from "@/lib/claudeApp";
import { useResource } from "@/lib/useResource";
import { useAuth } from "./AuthProvider";
import { ErrorBox } from "./ErrorBox";

/** Accord donné à une app d'IA (CLA-01, CLA-05) : elle a envoyé l'élève ici pour se connecter. */
export function ClaudeAccessView() {
  const request = accessRequest(useSearchParams());
  return request ? <Asking request={request} /> : <Invalid />;
}

function Invalid({ detail, onRetry }: { detail?: string; onRetry?: () => void }) {
  return (
    <section className="card grid gap-3">
      <h1 className="text-3xl font-bold">Connexion impossible</h1>
      {detail && <ErrorBox message={detail} onRetry={onRetry} />}
      <p>
        Cette page s&apos;ouvre depuis ton app d&apos;IA (Claude, Codex, Gemini…), quand tu y ajoutes Cursus.
        Reprends la connexion depuis l&apos;app.
      </p>
      <Link href="/settings#claude" className="btn btn-ghost w-fit">
        Voir comment faire
      </Link>
    </section>
  );
}

function Asking({ request }: { request: ClaudeAccessRequest }) {
  const { client_id: clientId, redirect_uri: redirectUri } = request;
  const {
    data: app,
    error,
    reload,
  } = useResource(useCallback(() => api.askingApp(clientId, redirectUri), [clientId, redirectUri]));
  if (error) return <Invalid detail={error} onRetry={reload} />;
  if (!app) return <p className="text-zinc-500">Chargement…</p>;
  return <Consent request={request} app={app} />;
}

function Consent({ request, app }: { request: ClaudeAccessRequest; app: AskingApp }) {
  const { user } = useAuth();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Site inconnu : l'élève confirme d'abord que c'est bien le sien.
  const [sure, setSure] = useState(false);
  const answer = async (approve: boolean) => {
    setBusy(true);
    setError(null);
    try {
      const { redirect_to } = await api.authorizeClaude(request, approve);
      window.location.assign(redirect_to);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setBusy(false);
    }
  };

  return (
    <section className="card grid grid-cols-[minmax(0,1fr)] gap-5 p-7">
      <div className="grid gap-1">
        <h1 className="text-3xl font-bold break-words">Connecter {app.name} à Cursus ?</h1>
        <p className="text-zinc-600 dark:text-zinc-400">
          Compte Cursus : <strong>{user?.username ?? user?.email}</strong>
        </p>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <div>
          <h2 className="font-sans text-base font-bold">L&apos;app pourra</h2>
          <ul className="mt-1 grid list-disc gap-1 pl-5 text-sm">
            <li>
              lire les cours que tu lui confies, leurs documents et ta mémoire d&apos;élève (page Profil)
            </li>
            <li>en écrire le plan, les leçons et les tests</li>
          </ul>
        </div>
        <div>
          <h2 className="font-sans text-base font-bold">Elle ne pourra pas</h2>
          <ul className="mt-1 grid list-disc gap-1 pl-5 text-sm">
            <li>voir tes autres cours, tes clés d&apos;IA ou tes amis</li>
            <li>supprimer ou partager un cours</li>
          </ul>
        </div>
      </div>
      {app.kind === "computer" && (
        <p className="rounded-xl border border-amber-300 bg-amber-50 p-3 text-sm dark:border-amber-800 dark:bg-amber-950/40">
          La demande vient d&apos;un programme de cet ordinateur, qui dit être {app.name}. N&apos;accepte que
          si tu viens de la lancer toi-même.
        </p>
      )}
      {app.kind === "site" && (
        <div className="grid gap-3 rounded-xl border border-amber-300 bg-amber-50 p-3 text-sm dark:border-amber-800 dark:bg-amber-950/40">
          <p>
            Cursus ne connaît pas ce site. L&apos;accès partira vers{" "}
            <strong className="break-all">{app.name}</strong>
            {app.claims && <>, qui dit s&apos;appeler « {app.claims} » (sans garantie)</>}. Si on t&apos;a
            envoyé ce lien, refuse.
          </p>
          <label className="flex items-start gap-2 font-semibold">
            <input
              type="checkbox"
              className="mt-1 accent-indigo-600"
              checked={sure}
              onChange={(e) => setSure(e.target.checked)}
            />
            Je connais ce site et je viens d&apos;y ajouter Cursus moi-même
          </label>
        </div>
      )}
      <p className="text-sm text-zinc-500">
        Cursus ne reçoit rien de ton compte dans cette app. Tu peux couper cet accès à tout moment dans
        Réglages.
      </p>
      {error && <ErrorBox message={error} />}
      <div className="flex flex-wrap gap-3">
        <button
          type="button"
          className="btn btn-rust"
          disabled={busy || (app.kind === "site" && !sure)}
          onClick={() => void answer(true)}
        >
          {busy ? "Un instant…" : "Connecter"}
        </button>
        <button type="button" className="btn btn-ghost" disabled={busy} onClick={() => void answer(false)}>
          Refuser
        </button>
      </div>
    </section>
  );
}
