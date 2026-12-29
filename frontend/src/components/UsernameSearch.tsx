"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

/** Champ « pseudo » avec les comptes qui commencent ainsi. Simple aide à la saisie : une recherche
 * ratée se tait, l'envoi dira ce qui ne va pas. */
export function UsernameSearch({
  id,
  value,
  onChange,
  onPick,
  disabled,
}: {
  id: string;
  value: string;
  onChange: (value: string) => void;
  /** Clic sur un pseudo proposé. */
  onPick: (name: string) => void;
  disabled?: boolean;
}) {
  const [found, setFound] = useState<{ query: string; names: string[] } | null>(null);
  const typed = value.trim();
  useEffect(() => {
    if (typed.length < 2) return;
    let stopped = false;
    const timer = setTimeout(() => {
      api.searchPlayers(typed).then(
        (names) => !stopped && setFound({ query: typed, names }),
        () => {},
      );
    }, 250);
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [typed]);
  const names = typed.length >= 2 && found?.query === typed ? found.names.filter((n) => n !== typed) : [];

  return (
    <div className="grid min-w-0 flex-1 gap-1">
      <input
        id={id}
        className="input w-full"
        value={value}
        maxLength={20}
        autoCapitalize="none"
        autoComplete="off"
        spellCheck={false}
        disabled={disabled}
        placeholder="Pseudo de ton pote"
        aria-label="Pseudo du co-auteur"
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={(e) => {
          // Dans un formulaire plus grand (création), Entrée ajoute le pseudo sans tout envoyer.
          if (e.key !== "Enter") return;
          e.preventDefault();
          if (typed) onPick(typed);
        }}
      />
      {names.length > 0 && (
        <div className="flex flex-wrap gap-1 pt-1" role="status">
          {names.slice(0, 5).map((n) => (
            <button key={n} type="button" className="chip" disabled={disabled} onClick={() => onPick(n)}>
              + {n}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
