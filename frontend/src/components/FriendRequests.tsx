"use client";

import { useCallback, useState } from "react";
import { api } from "@/lib/api";
import type { Friends } from "@/lib/friends";
import { usePolling, useResource } from "@/lib/useResource";
import { ErrorBox } from "./ErrorBox";

/** Demandes d'ami reçues, à accepter ou refuser. */
export function RequestList({
  received,
  onChange,
  onFailed,
}: {
  received: Friends["received"];
  onChange: (friends: Friends) => void;
  onFailed: () => void;
}) {
  const [error, setError] = useState<string | null>(null);
  const send = (request: Promise<Friends>) => {
    setError(null);
    request.then(onChange, (e: unknown) => {
      setError(e instanceof Error ? e.message : String(e));
      onFailed();
    });
  };
  if (received.length === 0 && !error) return null;
  return (
    <section className="grid gap-3" aria-label="Demandes d'ami">
      {error && <ErrorBox message={error} />}
      {received.map((p) => (
        <article key={p.user_id} className="card pop flex flex-wrap items-center justify-between gap-3">
          <p>
            <span aria-hidden>👋 </span>
            <strong>{p.username}</strong> veut t&apos;ajouter en ami.
            <span className="text-sm text-zinc-500">
              {" "}
              Vous verrez l&apos;un et l&apos;autre vos XP, votre niveau et votre série.
            </span>
          </p>
          <span className="flex gap-2">
            <button
              type="button"
              className="btn btn-rust btn-sm"
              onClick={() => send(api.acceptFriend(p.user_id))}
            >
              Accepter
            </button>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={() => send(api.declineFriend(p.user_id))}
            >
              Refuser
            </button>
          </span>
        </article>
      ))}
    </section>
  );
}

/** Demandes en attente, sur l'accueil (rien s'il n'y en a pas). */
export function PendingFriendRequests({ onAnswered }: { onAnswered: () => void }) {
  const { data, reload, setData } = useResource(useCallback(() => api.getFriends(), []));
  usePolling(true, reload, 30_000);
  if (!data) return null;
  return (
    <RequestList
      received={data.received}
      onFailed={reload}
      onChange={(friends) => {
        setData(friends);
        onAnswered();
      }}
    />
  );
}
