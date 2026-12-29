"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/api";
import { accessRequest, accessTarget } from "@/lib/claudeApp";
import { useAuth } from "./AuthProvider";
import { ErrorBox } from "./ErrorBox";

/** Accord donné à l'app Claude (CLA-01) : elle a envoyé l'élève ici depuis « Connecter ». */
export function ClaudeAccessView() {
  const { user } = useAuth();
  const request = accessRequest(useSearchParams());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const target = request ? accessTarget(request.redirect_uri) : "unknown";

  if (!request || target === "unknown")
    return (
      <section className="card grid gap-3">
        <h1 className="text-3xl font-bold">Lien de connexion invalide</h1>
        <p>
          Cette page s&apos;ouvre depuis Claude, quand tu y ajoutes le connecteur Cursus. Reprends depuis
          Claude, avec le bouton « Connecter ».
        </p>
        <Link href="/settings#claude" className="btn btn-ghost w-fit">
          Voir comment faire
        </Link>
      </section>
    );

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
    <section className="card grid gap-5 p-7">
      <div className="grid gap-1">
        <h1 className="text-3xl font-bold">Connecter Claude à Cursus ?</h1>
        <p className="text-zinc-600 dark:text-zinc-400">
          Compte Cursus : <strong>{user?.username ?? user?.email}</strong>
        </p>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <div>
          <h2 className="font-sans text-base font-bold">Claude pourra</h2>
          <ul className="mt-1 grid list-disc gap-1 pl-5 text-sm">
            <li>
              lire les cours que tu lui confies, leurs documents et ta mémoire d&apos;élève (page Profil)
            </li>
            <li>en écrire le plan, les leçons et les tests</li>
          </ul>
        </div>
        <div>
          <h2 className="font-sans text-base font-bold">Il ne pourra pas</h2>
          <ul className="mt-1 grid list-disc gap-1 pl-5 text-sm">
            <li>voir tes autres cours, tes clés d&apos;IA ou tes amis</li>
            <li>supprimer ou partager un cours</li>
          </ul>
        </div>
      </div>
      {target === "computer" && (
        <p className="rounded-xl border border-amber-300 bg-amber-50 p-3 text-sm dark:border-amber-800 dark:bg-amber-950/40">
          La demande vient d&apos;un programme de cet ordinateur (Claude Code). N&apos;accepte que si tu viens
          de la lancer toi-même.
        </p>
      )}
      <p className="text-sm text-zinc-500">
        Cursus ne reçoit rien de ton compte Claude. Tu peux couper cet accès à tout moment dans Réglages.
      </p>
      {error && <ErrorBox message={error} />}
      <div className="flex flex-wrap gap-3">
        <button type="button" className="btn btn-rust" disabled={busy} onClick={() => void answer(true)}>
          {busy ? "Un instant…" : "Connecter Claude"}
        </button>
        <button type="button" className="btn btn-ghost" disabled={busy} onClick={() => void answer(false)}>
          Refuser
        </button>
      </div>
    </section>
  );
}
