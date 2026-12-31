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

/** Écran montré à la place de toute page tant que le compte n'a pas de pseudo (ACC-07). */
export function UsernameStep() {
  const { logout } = useAuth();
  return (
    <div className="flex flex-1 flex-col items-center justify-center gap-6 p-6">
      <span className="brand text-3xl">
        Cursus <i>· carnet</i>
      </span>
      <section className="card grid w-full max-w-md gap-4 p-7" aria-labelledby="choisir-pseudo">
        <h1 id="choisir-pseudo" className="text-2xl font-bold">
          Choisis ton pseudo
        </h1>
        <p className="text-zinc-600 dark:text-zinc-300">
          Chaque compte en a un maintenant : c&apos;est le nom que tes amis voient et cherchent. Tu pourras le
          changer dans Réglages.
        </p>
        <UsernameForm submitLabel="Continuer" />
        <button type="button" className="w-fit text-sm text-zinc-500 underline" onClick={() => void logout()}>
          Se déconnecter
        </button>
      </section>
    </div>
  );
}
