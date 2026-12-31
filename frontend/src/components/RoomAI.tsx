"use client";

import Link from "next/link";
import { api } from "@/lib/api";
import { AI_LIMITS, formatSpent, type Room } from "@/lib/rooms";

/**
 * Salon participatif : chacun décide si son IA écrit des questions, avec une limite facultative,
 * et voit combien de fois chaque IA a servi.
 */
export function RoomAI({ room, send }: { room: Room; send: (request: Promise<Room>) => Promise<boolean> }) {
  const mine = room.my_ai;
  const busy = room.status === "writing" || room.status === "preparing";
  const helpers = room.players.filter((p) => p.ai);
  return (
    <section className="card grid gap-3" aria-labelledby="ia-salon">
      <h2 id="ia-salon" className="text-xl font-bold">
        🤝 Nos IA, chacun son tour
      </h2>
      <p className="text-sm text-zinc-500">
        Quand il manque des questions, l&apos;IA qui a le moins servi en écrit, aux frais de son joueur.
      </p>
      {helpers.length > 0 ? (
        <ul className="flex flex-wrap gap-2">
          {helpers.map((p) => (
            <li key={p.user_id} className="tag tag-teal">
              {p.username}
              {p.is_me && " (toi)"} · {p.ai_turns} fois
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm">Personne ne prête son IA pour l&apos;instant.</p>
      )}
      <label className="flex items-center gap-2 font-semibold">
        <input
          type="checkbox"
          checked={mine !== null}
          onChange={(e) => void send(api.shareAIInRoom(room.code, e.target.checked, null))}
        />
        Mon IA participe
      </label>
      {mine && (
        <div className="grid gap-3">
          <label className="flex flex-wrap items-center gap-2 text-sm">
            Ma limite dans ce salon
            <select
              className="input w-auto"
              value={mine.limit_usd ?? ""}
              onChange={(e) =>
                void send(api.shareAIInRoom(room.code, true, e.target.value ? Number(e.target.value) : null))
              }
            >
              {AI_LIMITS.map((l) => (
                <option key={l.label} value={l.value ?? ""}>
                  {l.label}
                </option>
              ))}
            </select>
            <span className="text-zinc-500">{formatSpent(mine.spent_usd)} dépensé</span>
          </label>
          {!room.is_host && (
            <div className="grid gap-1">
              <button
                type="button"
                className="btn btn-ghost btn-sm w-fit"
                disabled={busy}
                onClick={() => void send(api.writeInRoom(room.code))}
              >
                Écrire ma part maintenant
              </button>
              <p className="text-sm text-zinc-500">
                À utiliser si ton IA est un abonnement Claude : il n&apos;écrit que si tu le lances toi-même.
              </p>
            </div>
          )}
        </div>
      )}
      {!mine && (
        <p className="text-sm text-zinc-500">
          Il te faut une IA dans tes{" "}
          <Link href="/settings" className="underline">
            Réglages
          </Link>{" "}
          : la tienne, ou celle qu&apos;un ami te prête (à ses frais, dans la limite de son prêt).
        </p>
      )}
    </section>
  );
}
