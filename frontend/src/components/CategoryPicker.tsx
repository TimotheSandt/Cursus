"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { THEME_INFO } from "@/lib/culture";
import { type Category, isTheme, matchingThemes } from "@/lib/editor";
import { useResource } from "@/lib/useResource";

/** Choisir une catégorie parmi celles qui existent, ou en créer une (CUL-29). */
export function CategoryPicker({
  value,
  optional = false,
  onChange,
}: {
  value: Category;
  optional?: boolean;
  onChange: (next: Category) => void;
}) {
  const [typed, setTyped] = useState("");
  const [query, setQuery] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const change = useRef<HTMLButtonElement>(null);
  const name = typed.trim();
  // Cherche quand on s'arrête de taper.
  useEffect(() => {
    const timer = setTimeout(() => setQuery(name), 250);
    return () => clearTimeout(timer);
  }, [name]);
  const chosen = !!(value.theme || value.subject);
  // La réponse garde sa recherche : pendant la suivante, l'ancienne reste affichée.
  const { data, error } = useResource(
    useCallback(
      () =>
        chosen ? Promise.resolve(null) : api.editorCategories(query).then((found) => ({ ...found, query })),
      [chosen, query],
    ),
  );

  const pick = (next: Category) => {
    onChange(next);
    setTyped("");
    setQuery("");
    // Le champ de recherche disparaît : le clavier continue depuis ce qui le remplace.
    requestAnimationFrame(() => (next.theme || next.subject ? change : input).current?.focus());
  };

  if (chosen) {
    const theme = THEME_INFO[value.theme];
    return (
      <div className="grid gap-1 text-sm">
        Catégorie
        <div className="flex flex-wrap items-center gap-3">
          <span className="chip max-w-full !border-[var(--navy)] !bg-[var(--navy)] break-words text-white">
            {theme?.icon ?? "✨"} {value.subject || theme?.label}
          </span>
          <button
            ref={change}
            type="button"
            className="underline"
            aria-label="Changer de catégorie"
            onClick={() => pick({ theme: "", subject: "" })}
          >
            {optional ? "Enlever" : "Changer"}
          </button>
        </div>
        {!theme && (
          <span className="text-zinc-500">
            Nouvelle catégorie : l&apos;IA corrige son nom et la range. Si elle existe déjà sous un autre nom,
            c&apos;est celle-là qui sert.
          </span>
        )}
      </div>
    );
  }

  const themes = matchingThemes(name);
  const known = data?.categories ?? [];
  // Pas avant la réponse : on proposerait de créer ce qui existe.
  const canCreate = name.length >= 2 && data?.query === name && !data.exact && !isTheme(name);
  return (
    <div className="grid min-w-0 gap-2 text-sm" role="group" aria-label="Catégorie">
      <label className="grid min-w-0 gap-1">
        {optional ? "Catégorie (facultatif)" : "Catégorie"}
        <input
          ref={input}
          type="search"
          className="input"
          maxLength={120}
          value={typed}
          placeholder="Cherche ou crée : sciences, les volcans…"
          onChange={(e) => setTyped(e.target.value)}
          onKeyDown={(e) => {
            // Entrée ne doit pas envoyer tout le formulaire.
            if (e.key === "Enter") e.preventDefault();
          }}
        />
      </label>
      <div className="flex max-h-56 flex-wrap items-center gap-2 overflow-y-auto">
        {themes.map((code) => (
          <button
            key={code}
            type="button"
            className="chip"
            onClick={() => pick({ theme: code, subject: "" })}
          >
            {THEME_INFO[code].icon} {THEME_INFO[code].label}
          </button>
        ))}
        {known.map((c) => (
          <button
            key={c.subject}
            type="button"
            className="chip max-w-full text-left break-words"
            title={`${THEME_INFO[c.theme]?.label ?? ""} · ${c.questions} question${c.questions > 1 ? "s" : ""}`}
            onClick={() => pick({ theme: c.theme, subject: c.subject })}
          >
            {THEME_INFO[c.theme]?.icon} {c.subject}
          </button>
        ))}
        {canCreate && (
          <button
            type="button"
            className="chip max-w-full border-dashed text-left break-words"
            onClick={() => pick({ theme: "", subject: name })}
          >
            ➕ Créer «&nbsp;{name}&nbsp;»
          </button>
        )}
      </div>
      {error && (
        <span className="text-zinc-500" role="alert">
          {error}
        </span>
      )}
      {canCreate && known.length > 0 && (
        <span className="text-zinc-500">
          Vérifie d&apos;abord que ce n&apos;est pas l&apos;une de celles-ci.
        </span>
      )}
    </div>
  );
}
