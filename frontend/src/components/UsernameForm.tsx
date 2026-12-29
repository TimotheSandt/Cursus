"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "./AuthProvider";

/** Choisir ou changer son pseudo, celui que les autres joueurs voient et cherchent. */
export function UsernameForm({ submitLabel = "Enregistrer" }: { submitLabel?: string }) {
  const { user, setUser } = useAuth();
  const [value, setValue] = useState(user?.username ?? "");
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const changed = value.trim() !== (user?.username ?? "");

  return (
    <form
      className="grid gap-2"
      onSubmit={(e) => {
        e.preventDefault();
        setBusy(true);
        setError(null);
        api.setUsername(value.trim()).then(
          (u) => {
            setBusy(false);
            setSaved(true);
            setUser(u);
          },
          (err: unknown) => {
            setBusy(false);
            setError(err instanceof Error ? err.message : String(err));
          },
        );
      }}
    >
      <div className="flex flex-wrap gap-2">
        <input
          className="input min-w-0 flex-1 sm:max-w-xs"
          value={value}
          minLength={3}
          maxLength={20}
          autoComplete="nickname"
          autoCapitalize="none"
          spellCheck={false}
          aria-label="Pseudo"
          placeholder="Ton pseudo"
          onChange={(e) => {
            setValue(e.target.value);
            setSaved(false);
          }}
        />
        <button type="submit" className="btn" disabled={busy || !changed || value.trim().length < 3}>
          {busy ? "…" : submitLabel}
        </button>
      </div>
      {error ? (
        <p role="alert" className="text-sm text-red-600">
          {error}
        </p>
      ) : (
        <p className="text-sm text-zinc-500" role="status">
          {saved && !changed
            ? "Pseudo enregistré."
            : "3 à 20 caractères, sans espace. Ton e-mail n'est jamais montré aux autres joueurs."}
        </p>
      )}
    </form>
  );
}

/** Carte affichée avant d'entrer dans les salons, tant qu'on n'a pas de pseudo. */
export function UsernameGate() {
  return (
    <section className="card grid gap-3" aria-labelledby="pseudo">
      <h2 id="pseudo" className="text-2xl font-bold">
        Choisis d&apos;abord un pseudo
      </h2>
      <p className="text-zinc-600 dark:text-zinc-300">
        C&apos;est le nom que tes amis verront au classement, et celui qu&apos;ils taperont pour
        t&apos;inviter.
      </p>
      <UsernameForm submitLabel="C'est parti" />
    </section>
  );
}
