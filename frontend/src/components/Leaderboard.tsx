"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import { api } from "@/lib/api";
import {
  type Board,
  BOARDS,
  type LeaderboardRow,
  type Period,
  PERIODS,
  standingText,
  topRows,
  valueLabel,
} from "@/lib/friends";
import { medal } from "@/lib/rooms";
import { useResource } from "@/lib/useResource";
import { ErrorBox } from "./ErrorBox";

function Row({ row, board, compact = false }: { row: LeaderboardRow; board: Board; compact?: boolean }) {
  return (
    <li
      className={`flex items-center gap-3 rounded-xl px-3 ${compact ? "py-1.5" : "py-2.5"} ${row.is_me ? "bg-[var(--soft)]" : ""}`}
    >
      <span className="w-8 shrink-0 text-center text-lg font-bold">
        {row.rank === null ? <span className="text-zinc-400">–</span> : medal(row.rank)}
      </span>
      <span className="min-w-0 flex-1">
        <span className="block truncate font-semibold">
          {row.username}
          {row.is_me && <span className="font-normal text-zinc-500"> · toi</span>}
        </span>
        {!compact && (
          <span className="block text-sm text-zinc-500">
            Niv. {row.level}
            {row.streak > 0 && ` · 🔥 ${row.streak} j`}
          </span>
        )}
      </span>
      <span className="shrink-0 font-bold tabular-nums">{valueLabel(board, row)}</span>
    </li>
  );
}

/** Classement entre amis : une activité, une période. */
export function LeaderboardCard() {
  const [board, setBoard] = useState<Board>("global");
  const [period, setPeriod] = useState<Period>("week");
  const { data, error, reload } = useResource(
    useCallback(() => api.getLeaderboard(board, period), [board, period]),
  );
  return (
    <section className="card grid min-w-0 content-start gap-4" aria-labelledby="classement">
      <h2 id="classement" className="text-2xl font-bold">
        Classement
      </h2>
      <div className="flex flex-wrap gap-2" role="group" aria-label="Activité">
        {BOARDS.map((b) => (
          <button
            key={b.value}
            type="button"
            className="chip"
            aria-pressed={board === b.value}
            onClick={() => setBoard(b.value)}
          >
            {b.label}
          </button>
        ))}
      </div>
      <p className="text-sm text-zinc-500">{BOARDS.find((b) => b.value === board)?.hint}</p>
      {board !== "daily" && (
        <div className="flex flex-wrap gap-2" role="group" aria-label="Période">
          {PERIODS.map((p) => (
            <button
              key={p.value}
              type="button"
              className="chip"
              aria-pressed={period === p.value}
              onClick={() => setPeriod(p.value)}
            >
              {p.label}
            </button>
          ))}
        </div>
      )}
      {error && <ErrorBox message={error} onRetry={reload} />}
      {!data && !error && <p className="text-zinc-500">Chargement…</p>}
      {data && (
        <>
          <ol className="grid gap-1">
            {data.rows.map((r) => (
              <Row key={r.user_id} row={r} board={data.board} />
            ))}
          </ol>
          <p className="text-sm text-zinc-500" role="status">
            {data.rows.length > 1 ? standingText(data) : "Ajoute un ami pour te mesurer à quelqu'un."}
          </p>
        </>
      )}
    </section>
  );
}

/** Accueil : les premiers de la semaine (rien tant qu'on n'a pas d'ami). */
export function MiniLeaderboard({ className = "" }: { className?: string }) {
  const { data } = useResource(useCallback(() => api.getLeaderboard("global", "week"), []));
  if (!data || data.rows.length < 2) return null;
  return (
    <section className={`card grid gap-3 ${className}`} aria-labelledby="mini-classement">
      <h2 id="mini-classement" className="font-sans text-sm font-bold tracking-wide text-zinc-500 uppercase">
        Entre amis, cette semaine
      </h2>
      <ol className="-mx-3 grid gap-0.5">
        {topRows(data.rows).map((r) => (
          <Row key={r.user_id} row={r} board="global" compact />
        ))}
      </ol>
      <Link href="/amis" className="text-sm font-semibold text-indigo-600 dark:text-indigo-300">
        Tous les classements →
      </Link>
    </section>
  );
}
