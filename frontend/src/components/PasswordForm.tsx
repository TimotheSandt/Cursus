"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "./AuthProvider";
import { NewPasswordField } from "./PasswordField";

/** Changer son mot de passe, ou en choisir un pour un compte créé avec un service (Réglages). */
export function PasswordForm() {
  const { user, setUser } = useAuth();
  const hasPassword = user?.has_password ?? true;
  const [current, setCurrent] = useState("");
  const [password, setPassword] = useState("");
  const [state, setState] = useState<"idle" | "busy" | "done">("idle");
  const [error, setError] = useState<string | null>(null);

  return (
    <form
      className="grid gap-3 sm:max-w-sm"
      onSubmit={(e) => {
        e.preventDefault();
        setState("busy");
        setError(null);
        api.changePassword(current, password).then(
          () => {
            setCurrent("");
            setPassword("");
            setState("done");
            if (user) setUser({ ...user, has_password: true });
          },
          (err: unknown) => {
            setState("idle");
            setError(err instanceof Error ? err.message : String(err));
          },
        );
      }}
    >
      {hasPassword && (
        <label className="grid gap-1 text-sm">
          Mot de passe actuel
          <input
            type="password"
            required
            maxLength={200}
            autoComplete="current-password"
            value={current}
            onChange={(e) => {
              setCurrent(e.target.value);
              setState("idle");
            }}
            className="input"
          />
        </label>
      )}
      <NewPasswordField label="Nouveau mot de passe" value={password} onChange={setPassword} />
      {error && (
        <p role="alert" className="text-sm text-red-600">
          {error}
        </p>
      )}
      {state === "done" && (
        <p role="status" className="text-sm text-zinc-500">
          Mot de passe enregistré. Tes autres appareils sont déconnectés.
        </p>
      )}
      <button type="submit" className="btn w-fit" disabled={state === "busy"}>
        {state === "busy" ? "…" : hasPassword ? "Changer" : "Choisir ce mot de passe"}
      </button>
    </form>
  );
}
