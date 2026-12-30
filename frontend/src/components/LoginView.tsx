"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useState, type FormEvent } from "react";
import { api } from "@/lib/api";
import { useAuth } from "./AuthProvider";
import { NewPasswordField } from "./PasswordField";

/** Page de retour après connexion : chemin interne seulement (pas de redirection ouverte). */
export function safeNext(next: string | null): string {
  return next && next.startsWith("/") && !next.startsWith("//") && next !== "/login" ? next : "/";
}

export function LoginView() {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [username, setUsername] = useState("");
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
      const user =
        mode === "login"
          ? await api.login(email, password)
          : await api.register(email, password, username.trim());
      setUser(user);
      // Venu par un lien (salon, cours partagé) : on y va ; sinon les réglages, pour l'IA.
      router.replace(mode === "register" && next === "/" ? "/settings?welcome=1" : next);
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
      className={`flex-1 rounded-lg px-3 py-1.5 text-sm font-semibold ${
        mode === value ? "bg-[var(--card)] text-indigo-600 shadow dark:text-indigo-300" : "text-zinc-500"
      }`}
    >
      {label}
    </button>
  );

  return (
    <div className="grid flex-1 lg:grid-cols-[minmax(0,1fr)_480px]">
      <div className="flex flex-col justify-between gap-10 border-zinc-200 p-8 lg:border-r lg:p-16 dark:border-zinc-800">
        <span className="brand text-3xl">
          Cursus <i>· carnet</i>
        </span>
        <div className="grid gap-4">
          <h1 className="text-4xl leading-tight font-bold lg:text-5xl">
            Ton carnet d&apos;explorateur du savoir
          </h1>
          <p className="reading max-w-xl text-zinc-600 dark:text-zinc-400">
            Choisis un sujet : l&apos;IA trace un chemin de leçons à manipuler, des simulations aux exercices
            concrets. Chaque notion apprise s&apos;encre sur ton carnet.
          </p>
        </div>
        <KnowledgeMap />
      </div>
      <div className="flex items-center justify-center p-6">
        <section className="card grid w-full max-w-sm gap-5 p-7" aria-label="Connexion">
          <h2 className="text-2xl font-bold">{mode === "login" ? "Bon retour" : "Ouvrir mon carnet"}</h2>
          <div className="flex gap-1 rounded-xl bg-zinc-100 p-1 dark:bg-zinc-900">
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
                className="input"
              />
            </label>
            {mode === "register" && (
              <label className="grid gap-1 text-sm">
                Pseudo
                <input
                  required
                  minLength={3}
                  maxLength={20}
                  autoComplete="nickname"
                  autoCapitalize="none"
                  spellCheck={false}
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="input"
                />
                <span className="text-xs text-zinc-500">
                  Pour que tes amis te retrouvent. 3 à 20 caractères, sans espace.
                </span>
              </label>
            )}
            {mode === "register" ? (
              <NewPasswordField value={password} onChange={setPassword} />
            ) : (
              <label className="grid gap-1 text-sm">
                Mot de passe
                <input
                  type="password"
                  required
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="input"
                />
              </label>
            )}
            {error && (
              <p role="alert" className="text-sm text-red-600">
                {error}
              </p>
            )}
            <button type="submit" disabled={busy} className="btn w-full">
              {busy ? "…" : mode === "login" ? "Se connecter" : "Créer mon compte"}
            </button>
          </form>
          {mode === "register" && (
            <p className="text-sm text-zinc-500">
              Après l&apos;inscription, connecte ton app Claude ou ajoute ta clé d&apos;IA (Anthropic ou
              Gemini) dans Réglages pour écrire tes cours.
            </p>
          )}
        </section>
      </div>
    </div>
  );
}

/** Petite carte du savoir en partie explorée (M01), purement décorative. */
function KnowledgeMap() {
  return (
    <svg width="100%" viewBox="0 0 520 260" className="max-w-lg" aria-hidden>
      <path
        d="M60 200C110 200 110 120 160 120S220 150 270 150 330 70 380 70 430 120 470 120M160 120C160 80 200 80 200 40M270 150C270 190 330 190 330 230"
        style={{ stroke: "var(--ink-line)" }}
        strokeWidth="2"
        fill="none"
      />
      <circle cx="60" cy="200" r="16" style={{ fill: "var(--ink-line)" }} />
      <circle cx="160" cy="120" r="22" style={{ fill: "var(--ink-line)" }} />
      <circle
        cx="270"
        cy="150"
        r="20"
        style={{ fill: "var(--paper)", stroke: "var(--rust)" }}
        strokeWidth="3"
      />
      {[
        [200, 40, 14],
        [380, 70, 18],
        [470, 120, 14],
        [330, 230, 14],
      ].map(([cx, cy, r]) => (
        <circle
          key={cx}
          cx={cx}
          cy={cy}
          r={r}
          fill="none"
          style={{ stroke: "var(--lock)" }}
          strokeWidth="2"
          strokeDasharray="4 4"
        />
      ))}
    </svg>
  );
}
