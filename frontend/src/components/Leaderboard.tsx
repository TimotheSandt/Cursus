"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import { api } from "@/lib/api";
import {
  type Board,
  BOARDS,
  type Leaderboard,
  type LeaderboardRow,
  type Period,
  PERIODS,
  type Scope,
  SCOPES,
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

function Chips<T extends string>({
  label,
  options,
  value,
  onChange,
}: {
  label: string;
  options: { value: T; label: string }[];
  value: T;
  onChange: (value: T) => void;
}) {
  return (
    <div className="flex flex-wrap gap-2" role="group" aria-label={label}>
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          className="chip"
          aria-pressed={value === o.value}
          onClick={() => onChange(o.value)}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

/** Accord pour apparaître dans le classement de tout le site, ou retrait. */
function SiteConsent({ joined, onChanged }: { joined: boolean; onChanged: () => void }) {
  const [error, setError] = useState<string | null>(null);
  const set = (value: boolean) => {
    setError(null);
    api
      .joinSiteRanking(value)
      .then(onChanged, (e: unknown) => setError(e instanceof Error ? e.message : String(e)));
  };
  return (
    <div className="grid justify-items-start gap-2 border-t border-zinc-200 pt-4 dark:border-zinc-800">
      <p className="text-sm text-zinc-500">
        {joined
          ? "Tu apparais ici : tous les comptes voient ton pseudo, tes XP, ton niveau et ta série."
          : "Tu n'apparais pas ici. Si tu acceptes, tous les comptes verront ton pseudo, tes XP, ton niveau, ta série et ton score au défi du jour, jamais ton e-mail ni tes cours."}
      </p>
      <button
        type="button"
        className={`btn btn-sm ${joined ? "btn-ghost" : ""}`}
        onClick={() => set(!joined)}
      >
        {joined ? "Ne plus apparaître" : "Apparaître dans ce classement"}
      </button>
      {error && (
        <p role="alert" className="text-sm text-red-600">
          {error}
        </p>
      )}
    </div>
  );
}

/** Classement entre amis ou de tout le site : une activité, une période. */
export function LeaderboardCard() {
  const [scope, setScope] = useState<Scope>("friends");
  const [board, setBoard] = useState<Board>("global");
  const [period, setPeriod] = useState<Period>("week");
  const { data, error, reload } = useResource(
    useCallback(() => api.getLeaderboard(board, period, scope), [board, period, scope]),
  );
  return (
    <section className="card grid min-w-0 content-start gap-4" aria-labelledby="classement">
      <h2 id="classement" className="text-2xl font-bold">
        Classement
      </h2>
      <Chips label="Qui" options={SCOPES} value={scope} onChange={setScope} />
      <Chips label="Activité" options={BOARDS} value={board} onChange={setBoard} />
      <p className="text-sm text-zinc-500">{BOARDS.find((b) => b.value === board)?.hint}</p>
      {board !== "daily" && <Chips label="Période" options={PERIODS} value={period} onChange={setPeriod} />}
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
            {statusText(data)}
          </p>
          {data.scope === "site" && <SiteConsent joined={data.joined} onChanged={reload} />}
        </>
      )}
    </section>
  );
}

function statusText(data: Leaderboard): string {
  if (data.scope === "site" && data.rows.length === 0) return "Personne dans ce classement pour l'instant.";
  if (data.scope === "friends" && data.rows.length < 2) return "Ajoute un ami pour te mesurer à quelqu'un.";
  return standingText(data);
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
