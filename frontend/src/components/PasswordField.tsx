"use client";

import { useCallback, useState } from "react";
import { api } from "@/lib/api";
import { useResource } from "@/lib/useResource";

/** Choisir un nouveau mot de passe : la règle du site, et un bouton pour relire ce qu'on tape. */
export function NewPasswordField({
  label = "Mot de passe",
  value,
  onChange,
}: {
  label?: string;
  value: string;
  onChange: (value: string) => void;
}) {
  const { data: options } = useResource(useCallback(() => api.authOptions(), []));
  const [shown, setShown] = useState(false);
  const min = options?.password_min_length;
  return (
    <div className="grid gap-1 text-sm">
      <label className="grid gap-1">
        {label}
        <input
          type={shown ? "text" : "password"}
          required
          minLength={min}
          maxLength={200}
          autoComplete="new-password"
          autoCapitalize="none"
          spellCheck={false}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          className="input"
        />
      </label>
      <div className="flex items-start justify-between gap-3 text-xs">
        <span className="text-zinc-500">
          {options &&
            (options.weak_passwords_allowed
              ? `${min} caractères au moins.`
              : `${min} caractères au moins, difficiles à deviner : par exemple quatre mots sans rapport.`)}
        </span>
        <button
          type="button"
          className="shrink-0 font-semibold text-indigo-600 dark:text-indigo-300"
          aria-pressed={shown}
          onClick={() => setShown((s) => !s)}
        >
          {shown ? "Masquer" : "Afficher"}
        </button>
      </div>
    </div>
  );
}
