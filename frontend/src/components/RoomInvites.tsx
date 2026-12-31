"use client";

import { useRouter } from "next/navigation";
import { useCallback, useState } from "react";
import { api } from "@/lib/api";
import type { RoomsOverview } from "@/lib/rooms";
import { usePolling, useResource } from "@/lib/useResource";
import { ErrorBox } from "./ErrorBox";

/** Invitations reçues, à accepter ou refuser. */
export function InviteList({
  invites,
  onAnswered,
}: {
  invites: RoomsOverview["invites"];
  onAnswered: () => void;
}) {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const fail = (e: unknown) => {
    setError(e instanceof Error ? e.message : String(e));
    onAnswered();
  };
  if (invites.length === 0 && !error) return null;
  return (
    <section className="grid gap-3" aria-label="Invitations à un salon">
      {error && <ErrorBox message={error} />}
      {invites.map((i) => (
        <article key={i.code} className="card pop flex flex-wrap items-center justify-between gap-3">
          <p>
            <span aria-hidden>⚔️ </span>
            <strong>{i.sender}</strong> t&apos;invite à un quiz : {i.title}
            <span className="text-sm text-zinc-500">
              {" "}
              · {i.players} joueur{i.players > 1 ? "s" : ""} dans le salon
            </span>
          </p>
          <span className="flex gap-2">
            <button
              type="button"
              className="btn btn-rust btn-sm"
              onClick={() => api.joinRoom(i.code).then(() => router.push(`/salons/${i.code}`), fail)}
            >
              Rejoindre
            </button>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={() => api.declineRoom(i.code).then(onAnswered, fail)}
            >
              Refuser
            </button>
          </span>
        </article>
      ))}
    </section>
  );
}

/** Invitations en attente, sur l'accueil et la culture G (rien s'il n'y en a pas). */
export function PendingInvites() {
  const { data, reload } = useResource(useCallback(() => api.getRooms(), []));
  usePolling(true, reload, 10_000);
  return data ? <InviteList invites={data.invites} onAnswered={reload} /> : null;
}
