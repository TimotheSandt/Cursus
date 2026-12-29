"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { api } from "@/lib/api";
import { useAuth } from "./AuthProvider";

/** Nouveau mot de passe, avec le lien donné par l'administrateur (jeton après « # »). */
export function PasswordResetView() {
  const { setUser } = useAuth();
  const [password, setPassword] = useState("");
  const [state, setState] = useState<"idle" | "busy" | "done">("idle");
  const [error, setError] = useState<string | null>(null);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const token = window.location.hash.slice(1);
    if (!token) {
      setError("Ce lien est incomplet : recopie-le en entier.");
      return;
    }
    setState("busy");
    setError(null);
    try {
      await api.resetPassword(token, password);
      setUser(null); // les sessions du compte sont fermées
      setState("done");
    } catch (e) {
      setState("idle");
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  return (
    <div className="flex flex-1 flex-col items-center justify-center gap-6 p-6">
      <span className="brand text-3xl">
        Cursus <i>· carnet</i>
      </span>
      <section className="card grid w-full max-w-sm gap-5 p-7">
        <h1 className="text-2xl font-bold">Nouveau mot de passe</h1>
        {state === "done" ? (
          <>
            <p role="status">C&apos;est changé. Connecte-toi avec ton nouveau mot de passe.</p>
            <Link href="/login" className="btn w-full">
              Se connecter
            </Link>
          </>
        ) : (
          <form onSubmit={submit} className="grid gap-3">
            <label className="grid gap-1 text-sm">
              Mot de passe
              <input
                type="password"
                required
                minLength={10}
                maxLength={200}
                autoComplete="new-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="input"
              />
              <span className="text-xs text-zinc-500">10 caractères au moins.</span>
            </label>
            {error && (
              <p role="alert" className="text-sm text-red-600">
                {error}
              </p>
            )}
            <button type="submit" disabled={state === "busy"} className="btn w-full">
              {state === "busy" ? "…" : "Enregistrer"}
            </button>
          </form>
        )}
      </section>
    </div>
  );
}
