"use client";

import Link from "next/link";
import { useState } from "react";
import { api } from "@/lib/api";
import { AuthorLimit } from "./AuthorLimit";
import { useAuth } from "./AuthProvider";
import { UsernameSearch } from "./UsernameSearch";

export type CoauthorsDraft = { names: string[]; limit: string };
export const NO_COAUTHORS: CoauthorsDraft = { names: [], limit: "" };

/** « Écrire à plusieurs », à la création : les invitations partent une fois le cours créé. */
export function CoauthorsField({
  draft,
  onChange,
  disabled,
}: {
  draft: CoauthorsDraft;
  onChange: (draft: CoauthorsDraft) => void;
  disabled: boolean;
}) {
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const same = (a: string, b: string) => a.toLowerCase() === b.toLowerCase();
  // Pseudo vérifié tout de suite : une faute de frappe se corrige avant de créer le cours.
  const add = async (value: string) => {
    const clean = value.trim();
    if (!clean) return;
    setError(null);
    try {
      const known = (await api.searchPlayers(clean)).find((n) => same(n, clean));
      if (!known) return setError(`Aucun autre compte n'a le pseudo « ${clean} ».`);
      if (!draft.names.some((n) => same(n, known))) onChange({ ...draft, names: [...draft.names, known] });
      setName("");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };
  return (
    <div className="grid gap-3 text-sm">
      <div className="flex flex-wrap items-start gap-2">
        <UsernameSearch
          id="co-auteur"
          value={name}
          onChange={setName}
          onPick={(n) => void add(n)}
          disabled={disabled}
          exclude={draft.names}
        />
        <button
          type="button"
          className="btn btn-ghost btn-sm"
          disabled={disabled || !name.trim()}
          onClick={() => void add(name)}
        >
          Ajouter
        </button>
      </div>
      {error && (
        <p role="alert" className="text-red-600">
          {error}
        </p>
      )}
      {draft.names.length > 0 && (
        <>
          <ul className="flex flex-wrap gap-2" aria-label="Co-auteurs à inviter">
            {draft.names.map((n) => (
              <li key={n} className="chip">
                {n}
                <button
                  type="button"
                  aria-label={`Retirer ${n}`}
                  disabled={disabled}
                  onClick={() => onChange({ ...draft, names: draft.names.filter((x) => x !== n) })}
                >
                  ✕
                </button>
              </li>
            ))}
          </ul>
          <AuthorLimit
            id="limite-creation"
            value={draft.limit}
            onChange={(limit) => onChange({ ...draft, limit })}
            disabled={disabled}
          />
          <p className="text-zinc-500">
            La limite est celle de ton IA ; chacun choisit la sienne. Le plan est écrit tout de suite par ton
            IA et compte comme un tour. Tant que personne n&apos;a accepté, ton IA écrit tout.
          </p>
        </>
      )}
    </div>
  );
}

/** Pseudo demandé avant d'inviter : c'est lui que les autres auteurs voient. */
export function CoauthorsSection(props: Parameters<typeof CoauthorsField>[0]) {
  const { user } = useAuth();
  if (user?.sharing_blocked) return null;
  return (
    <section className="grid gap-2 text-sm" aria-labelledby="a-plusieurs">
      <h2 id="a-plusieurs" className="font-sans font-bold text-zinc-600 dark:text-zinc-400">
        Écrire à plusieurs (facultatif)
      </h2>
      <p className="text-zinc-500">Vos IA écrivent chacune leur tour. Tu peux aussi inviter plus tard.</p>
      {user?.username ? (
        <CoauthorsField {...props} />
      ) : (
        <p className="text-zinc-500">
          Choisis d&apos;abord ton pseudo dans les{" "}
          <Link href="/settings" className="text-indigo-600 underline">
            Réglages
          </Link>
          .
        </p>
      )}
    </section>
  );
}
