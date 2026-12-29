"use client";

import { useCallback, useState } from "react";
import { api } from "@/lib/api";
import type { Friend, Friends } from "@/lib/friends";
import { usePlayerSearch } from "@/lib/usePlayerSearch";
import { usePolling, useResource } from "@/lib/useResource";
import { useAuth } from "./AuthProvider";
import { ErrorBox } from "./ErrorBox";
import { RequestList } from "./FriendRequests";
import { LeaderboardCard } from "./Leaderboard";
import { UsernameGate } from "./UsernameForm";

/** Amis et classements (AMI-*). */
export function FriendsView() {
  const { user } = useAuth();
  return (
    <>
      <header className="grid gap-1">
        <h1 className="text-4xl font-bold">Amis</h1>
        <p className="text-zinc-600 dark:text-zinc-300">
          Avance à ton rythme, et regarde qui apprend le plus cette semaine.
        </p>
      </header>
      {user?.username ? <Circle username={user.username} /> : <UsernameGate />}
    </>
  );
}

function Circle({ username }: { username: string }) {
  const { data, error, reload, setData } = useResource(useCallback(() => api.getFriends(), []));
  usePolling(true, reload, 15_000);
  // Le classement se recharge quand la liste d'amis change.
  const circle = data?.friends.map((f) => f.user_id).join(",");
  return (
    <>
      {error && !data && <ErrorBox message={error} onRetry={reload} />}
      {data && <RequestList received={data.received} onChange={setData} onFailed={reload} />}
      <div className="grid gap-6 md:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)] md:items-start">
        {data && <LeaderboardCard key={circle} />}
        <div className="grid min-w-0 content-start gap-6">
          <AddFriend username={username} data={data} onChange={setData} />
          {data && <FriendList friends={data.friends} onChange={setData} />}
        </div>
      </div>
    </>
  );
}

/** Chercher un pseudo et envoyer une demande. */
function AddFriend({
  username,
  data,
  onChange,
}: {
  username: string;
  data: Friends | null;
  onChange: (friends: Friends) => void;
}) {
  const [query, setQuery] = useState("");
  const [error, setError] = useState<string | null>(null);
  const search = usePlayerSearch(query);
  const friends = new Set(data?.friends.map((f) => f.username));
  const sent = new Set(data?.sent.map((p) => p.username));
  const send = (request: Promise<Friends>) => {
    setError(null);
    request.then(onChange, (e: unknown) => setError(e instanceof Error ? e.message : String(e)));
  };
  const chip = (name: string) => (
    <button
      key={name}
      type="button"
      className="chip"
      disabled={friends.has(name) || sent.has(name)}
      onClick={() => send(api.askFriend(name))}
    >
      {friends.has(name) ? `${name} · ami ✓` : sent.has(name) ? `${name} · demande envoyée` : `+ ${name}`}
    </button>
  );
  const problem = error ?? search.error;
  return (
    <section className="card grid gap-3" aria-labelledby="ajouter">
      <h2 id="ajouter" className="text-xl font-bold">
        Ajouter un ami
      </h2>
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
      {search.typed.length < 2 && data && data.suggestions.length > 0 && (
        <div className="grid gap-2">
          <p className="text-sm text-zinc-500">Déjà croisés en salon :</p>
          <div className="flex flex-wrap gap-2">{data.suggestions.map(chip)}</div>
        </div>
      )}
      {problem && (
        <p role="alert" className="text-sm text-red-600">
          {problem}
        </p>
      )}
      {data && data.sent.length > 0 && (
        <div className="grid gap-1 border-t border-zinc-200 pt-3 dark:border-zinc-800">
          <p className="text-sm text-zinc-500">En attente de réponse :</p>
          <ul>
            {data.sent.map((p) => (
              <li key={p.user_id} className="flex items-center justify-between gap-3">
                <span className="min-w-0 truncate font-semibold">{p.username}</span>
                <button
                  type="button"
                  className="text-sm text-zinc-500 underline"
                  aria-label={`Annuler la demande à ${p.username}`}
                  onClick={() => send(api.removeFriend(p.user_id))}
                >
                  Annuler
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
      <p className="text-sm text-zinc-500">
        Ton pseudo : <strong className="break-all">{username}</strong>. Donne-le à tes amis.
      </p>
    </section>
  );
}

function FriendList({ friends, onChange }: { friends: Friend[]; onChange: (friends: Friends) => void }) {
  // Retirer un ami demande une confirmation, sur sa ligne.
  const [asking, setAsking] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  return (
    <section className="card grid gap-3" aria-labelledby="mes-amis">
      <h2 id="mes-amis" className="text-xl font-bold">
        Mes amis{friends.length > 0 && ` (${friends.length})`}
      </h2>
      {friends.length === 0 && (
        <p className="text-sm text-zinc-500">
          Personne pour l&apos;instant. Tes amis voient ton pseudo, tes XP, ton niveau et ta série : jamais
          ton e-mail ni tes cours.
        </p>
      )}
      <ul className="grid gap-2">
        {friends.map((f) => (
          <li key={f.user_id} className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
            <span className="min-w-0">
              <span className="block truncate font-semibold">{f.username}</span>
              <span className="block text-sm text-zinc-500">
                Niv. {f.level} · {f.title}
                {f.streak > 0 && ` · 🔥 ${f.streak} j`}
              </span>
            </span>
            {asking === f.user_id ? (
              <span className="flex gap-3 text-sm">
                <button
                  type="button"
                  className="font-semibold text-red-600 underline"
                  onClick={() => {
                    setAsking(null);
                    setError(null);
                    api
                      .removeFriend(f.user_id)
                      .then(onChange, (e: unknown) => setError(e instanceof Error ? e.message : String(e)));
                  }}
                >
                  Oui, retirer
                </button>
                <button type="button" className="underline" onClick={() => setAsking(null)}>
                  Garder
                </button>
              </span>
            ) : (
              <button
                type="button"
                className="text-sm text-zinc-500 underline"
                aria-label={`Retirer ${f.username} de mes amis`}
                onClick={() => setAsking(f.user_id)}
              >
                Retirer
              </button>
            )}
          </li>
        ))}
      </ul>
      {error && (
        <p role="alert" className="text-sm text-red-600">
          {error}
        </p>
      )}
    </section>
  );
}
