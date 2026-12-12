"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useState, type FormEvent } from "react";
import { api } from "@/lib/api";
import { useAuth } from "./AuthProvider";

/** Page de retour après connexion : chemin interne seulement (pas de redirection ouverte). */
export function safeNext(next: string | null): string {
  return next && next.startsWith("/") && !next.startsWith("//") && next !== "/login" ? next : "/";
}

export function LoginView() {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const { setUser } = useAuth();
  const router = useRouter();
  const next = safeNext(useSearchParams().get("next"));

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const user = mode === "login" ? await api.login(email, password) : await api.register(email, password);
      setUser(user);
      router.replace(mode === "register" ? "/settings?welcome=1" : next);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const tab = (value: typeof mode, label: string) => (
    <button
      type="button"
      onClick={() => {
        setMode(value);
        setError(null);
      }}
      aria-pressed={mode === value}
      className={`flex-1 rounded-md px-3 py-1.5 text-sm font-medium ${
        mode === value ? "bg-white shadow dark:bg-zinc-800" : "text-zinc-500"
      }`}
    >
      {label}
    </button>
  );

  return (
    <section className="mx-auto grid w-full max-w-sm gap-5">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">Bienvenue sur Cursus</h1>
        <p className="mt-1 text-zinc-600 dark:text-zinc-400">
          Des cours interactifs écrits pour toi par l&apos;IA.
        </p>
      </div>
      <div className="flex gap-1 rounded-lg bg-zinc-100 p-1 dark:bg-zinc-900">
        {tab("login", "Se connecter")}
        {tab("register", "Créer un compte")}
      </div>
      <form onSubmit={submit} className="grid gap-3">
        <label className="grid gap-1 text-sm">
          E-mail
          <input
            type="email"
            required
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="rounded-lg border border-zinc-300 px-3 py-2 text-base dark:border-zinc-700 dark:bg-zinc-900"
          />
        </label>
        <label className="grid gap-1 text-sm">
          Mot de passe
          <input
            type="password"
            required
            minLength={mode === "register" ? 10 : undefined}
            autoComplete={mode === "login" ? "current-password" : "new-password"}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="rounded-lg border border-zinc-300 px-3 py-2 text-base dark:border-zinc-700 dark:bg-zinc-900"
          />
          {mode === "register" && <span className="text-xs text-zinc-500">10 caractères au moins.</span>}
        </label>
        {error && (
          <p role="alert" className="text-sm text-red-600">
            {error}
          </p>
        )}
        <button
          type="submit"
          disabled={busy}
          className="rounded-lg bg-indigo-600 px-4 py-2 font-medium text-white hover:bg-indigo-500 disabled:opacity-60"
        >
          {busy ? "…" : mode === "login" ? "Se connecter" : "Créer mon compte"}
        </button>
      </form>
      {mode === "register" && (
        <p className="text-sm text-zinc-500">
          Après l&apos;inscription, ajoute ta clé d&apos;IA (Anthropic ou Gemini) dans Réglages pour générer
          tes cours.
        </p>
      )}
    </section>
  );
}
