"use client";

import { useCallback, useState } from "react";
import { api } from "@/lib/api";
import type { Room } from "@/lib/rooms";
import { usePlayerSearch } from "@/lib/usePlayerSearch";
import { useResource } from "@/lib/useResource";

/** Faire venir ses amis : le code, le lien, ou une invitation par pseudo. */
export function InvitePanel({ room }: { room: Room }) {
  const [copied, setCopied] = useState(false);
  const [query, setQuery] = useState("");
  const [invited, setInvited] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const { data } = useResource(useCallback(() => api.getRooms(), []));
  const { data: circle } = useResource(useCallback(() => api.getFriends(), []));
  const search = usePlayerSearch(query);
  const here = new Set(room.players.map((p) => p.username));
  const friends = (circle?.friends ?? []).map((f) => f.username).filter((name) => !here.has(name));
  const recent = (data?.recent_players ?? []).filter((name) => !here.has(name) && !friends.includes(name));
  const problem = error ?? search.error;

  const copy = () => {
    const link = `${window.location.origin}/salons/${room.code}`;
    // `clipboard` n'existe qu'en https (ou sur localhost).
    if (!navigator.clipboard) {
      setError(`Copie impossible ici. Le lien : ${link}`);
      return;
    }
    navigator.clipboard.writeText(link).then(
      () => setCopied(true),
      () => setError(`Copie impossible. Le lien : ${link}`),
    );
  };
  const invite = (name: string) => {
    setError(null);
    api.inviteToRoom(room.code, name).then(
      () => setInvited((list) => [...list, name]),
      (e: unknown) => setError(e instanceof Error ? e.message : String(e)),
    );
  };
  const chip = (name: string) => (
    <button
      key={name}
      type="button"
      className="chip"
      disabled={invited.includes(name) || here.has(name)}
      onClick={() => invite(name)}
    >
      {here.has(name) ? `${name} · déjà là` : invited.includes(name) ? `${name} · invité ✓` : `+ ${name}`}
    </button>
  );

  return (
    <section className="card grid content-start gap-4" aria-labelledby="inviter">
      <h2 id="inviter" className="text-xl font-bold">
        Inviter
      </h2>
      <div className="flex flex-wrap items-center gap-3">
        <span className="font-mono text-3xl font-bold tracking-widest" aria-label="Code du salon">
          {room.code}
        </span>
        <button type="button" className="btn btn-ghost btn-sm" onClick={copy}>
          {copied ? "Lien copié ✓" : "Copier le lien"}
        </button>
      </div>
      <div className="grid gap-2">
        <input
          className="input"
          value={query}
          maxLength={20}
          autoCapitalize="none"
          autoComplete="off"
          spellCheck={false}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Chercher un pseudo…"
          aria-label="Chercher un pseudo"
        />
        {search.names && (
          <div className="flex flex-wrap gap-2" role="status">
            {search.names.length > 0 ? (
              search.names.map(chip)
            ) : (
              <span className="text-sm text-zinc-500">Personne n&apos;a un pseudo qui commence ainsi.</span>
            )}
          </div>
        )}
        {search.typed.length < 2 && friends.length > 0 && (
          <div className="grid gap-2">
            <p className="text-sm text-zinc-500">Tes amis :</p>
            <div className="flex flex-wrap gap-2">{friends.map(chip)}</div>
          </div>
        )}
        {search.typed.length < 2 && recent.length > 0 && (
          <div className="grid gap-2">
            <p className="text-sm text-zinc-500">Déjà croisés en salon :</p>
            <div className="flex flex-wrap gap-2">{recent.map(chip)}</div>
          </div>
        )}
      </div>
      {problem && <p className="text-sm break-all text-red-600">{problem}</p>}
    </section>
  );
}
