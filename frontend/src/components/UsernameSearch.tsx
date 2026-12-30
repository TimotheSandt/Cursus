"use client";

import { useCallback, useState } from "react";
import { api } from "@/lib/api";
import { exactPlayer, playerChoices } from "@/lib/playerChoices";
import { usePlayerSearch } from "@/lib/usePlayerSearch";
import { useResource } from "@/lib/useResource";

/** Champ « pseudo » avec une liste qui s'ouvre dès qu'on y entre : les amis d'abord, puis les
 * comptes dont le pseudo commence ainsi. Dit aussi si le pseudo tapé n'existe pas. */
export function UsernameSearch({
  id,
  value,
  onChange,
  onPick,
  disabled,
  label = "Pseudo du co-auteur",
  hideLabel = true,
  exclude = [],
  inputClass = "input w-full",
}: {
  id: string;
  value: string;
  onChange: (value: string) => void;
  /** Pseudo choisi dans la liste, ou validé avec Entrée. */
  onPick: (name: string) => void;
  disabled?: boolean;
  label?: string;
  hideLabel?: boolean;
  /** Pseudos déjà choisis, à ne plus proposer. */
  exclude?: string[];
  inputClass?: string;
}) {
  // Simple aide à la saisie : si une lecture échoue, l'envoi dira ce qui ne va pas.
  const { data: circle } = useResource(useCallback(() => api.getFriends(), []));
  const { typed, names, error } = usePlayerSearch(value);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const friends = (circle?.friends ?? []).map((f) => f.username);
  const choices = playerChoices(typed, friends, names, exclude);
  const exact = typed.length >= 2 && !error ? exactPlayer(typed, friends, names) : undefined;
  const shown = open && !disabled && choices.length > 0;

  const pick = (name: string) => {
    setOpen(false);
    setActive(-1);
    onPick(name);
  };

  return (
    <div className="grid min-w-0 flex-1 content-start gap-1">
      {!hideLabel && <label htmlFor={id}>{label}</label>}
      <div className="relative">
        <input
          id={id}
          role="combobox"
          aria-expanded={shown}
          aria-controls={`${id}-liste`}
          aria-autocomplete="list"
          aria-activedescendant={shown && active >= 0 ? `${id}-${active}` : undefined}
          aria-label={hideLabel ? label : undefined}
          className={inputClass}
          value={value}
          maxLength={20}
          autoCapitalize="none"
          autoComplete="off"
          spellCheck={false}
          disabled={disabled}
          placeholder={friends.length > 0 ? "Choisis un ami ou tape un pseudo" : "Tape un pseudo"}
          onFocus={() => setOpen(true)}
          onClick={() => setOpen(true)}
          onBlur={() => {
            setOpen(false);
            setActive(-1);
          }}
          onChange={(e) => {
            onChange(e.target.value);
            setOpen(true);
            setActive(-1);
          }}
          onKeyDown={(e) => {
            if (e.key === "ArrowDown" || e.key === "ArrowUp") {
              e.preventDefault();
              setOpen(true);
              if (choices.length > 0)
                setActive((a) =>
                  e.key === "ArrowDown" ? (a + 1) % choices.length : (a <= 0 ? choices.length : a) - 1,
                );
            } else if (e.key === "Escape") {
              setOpen(false);
              setActive(-1);
            } else if (e.key === "Enter") {
              // Dans un formulaire plus grand, Entrée choisit le pseudo sans tout envoyer.
              e.preventDefault();
              const chosen = shown ? choices[active]?.name : undefined;
              if (chosen ?? typed) pick(chosen ?? exact ?? typed);
            }
          }}
        />
        {shown && (
          <ul
            id={`${id}-liste`}
            role="listbox"
            aria-label="Pseudos proposés"
            className="absolute inset-x-0 top-full z-20 mt-1 max-h-64 overflow-y-auto rounded-xl border border-zinc-200 bg-[var(--card)] p-1 text-sm shadow-lg dark:border-zinc-700"
          >
            {choices.map((c, i) => (
              <li
                key={c.name}
                id={`${id}-${i}`}
                role="option"
                aria-selected={i === active}
                // Garde le champ actif : sinon la liste se ferme avant le clic.
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => pick(c.name)}
                className={`flex cursor-pointer items-center justify-between gap-2 rounded-lg px-3 py-2 hover:bg-zinc-100 dark:hover:bg-zinc-800 ${
                  i === active ? "bg-zinc-100 dark:bg-zinc-800" : ""
                }`}
              >
                <span className="min-w-0 truncate font-medium">{c.name}</span>
                {c.friend && <span className="tag shrink-0">ami</span>}
              </li>
            ))}
          </ul>
        )}
      </div>
      {typed && exact === null && (
        <p role="status" className="text-sm text-amber-700 dark:text-amber-400">
          Aucun autre compte n&apos;a ce pseudo.
        </p>
      )}
      {exact && (
        <p role="status" className="text-sm text-emerald-700 dark:text-emerald-400">
          ✓ Compte trouvé
        </p>
      )}
    </div>
  );
}
