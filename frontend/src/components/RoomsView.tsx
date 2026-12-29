"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useState } from "react";
import { api } from "@/lib/api";
import { DEFAULT_SETTINGS, parseCode, STATUS_LABELS } from "@/lib/rooms";
import { usePolling, useResetOnHide, useResource } from "@/lib/useResource";
import { useAuth } from "./AuthProvider";
import { ErrorBox } from "./ErrorBox";
import { InviteList } from "./RoomInvites";
import { RoomSettingsForm } from "./RoomSettingsForm";
import { UsernameGate } from "./UsernameForm";

/** Salons de quiz (SAL-*) : en créer un, en rejoindre un avec son code, répondre à une invitation. */
export function RoomsView() {
  const { user } = useAuth();
  return (
    <>
      <header className="grid gap-1">
        <Link href="/culture" className="text-sm font-semibold text-indigo-600 dark:text-indigo-300">
          ← Culture G
        </Link>
        <h1 className="text-4xl font-bold">Salons entre amis</h1>
        <p className="text-zinc-600 dark:text-zinc-300">
          Les mêmes 10 questions, au même moment, pour tout le salon. Une bonne réponse rapporte 100 points,
          et jusqu&apos;à 50 de plus si elle est rapide.
        </p>
      </header>
      {user?.username ? <Lobby username={user.username} /> : <UsernameGate />}
    </>
  );
}

function Lobby({ username }: { username: string }) {
  const router = useRouter();
  const { data, error, reload } = useResource(useCallback(() => api.getRooms(), []));
  usePolling(true, reload, 5000);
  const [settings, setSettings] = useState(DEFAULT_SETTINGS);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  useResetOnHide(() => {
    setBusy(false);
    setCode("");
  });

  const open = (request: Promise<{ code: string }>) => {
    setBusy(true);
    setActionError(null);
    request.then(
      (room) => router.push(`/salons/${room.code}`),
      (e: unknown) => {
        setBusy(false);
        setActionError(e instanceof Error ? e.message : String(e));
      },
    );
  };
  const parsed = parseCode(code);

  return (
    <>
      {error && !data && <ErrorBox message={error} onRetry={reload} />}
      {data && <InviteList invites={data.invites} onAnswered={reload} />}
      {actionError && <ErrorBox message={actionError} />}

      <div className="grid gap-4 md:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)] md:items-start">
        <section className="card grid gap-4" aria-labelledby="creer">
          <h2 id="creer" className="text-2xl font-bold">
            Créer un salon
          </h2>
          <RoomSettingsForm value={settings} onChange={setSettings} />
          <button
            type="button"
            className="btn btn-rust w-fit"
            disabled={busy}
            onClick={() => open(api.createRoom(settings))}
          >
            Ouvrir le salon
          </button>
        </section>

        <div className="grid gap-4">
          <section className="card grid gap-3" aria-labelledby="rejoindre">
            <h2 id="rejoindre" className="text-2xl font-bold">
              Rejoindre
            </h2>
            <form
              className="grid gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                if (parsed.length === 6) open(api.joinRoom(parsed));
              }}
            >
              <input
                className="input text-center font-mono text-xl tracking-widest uppercase"
                value={code}
                autoCapitalize="characters"
                autoComplete="off"
                spellCheck={false}
                onChange={(e) => setCode(e.target.value)}
                placeholder="AB3DEF"
                aria-label="Code du salon"
              />
              <button type="submit" className="btn" disabled={busy || parsed.length !== 6}>
                Entrer
              </button>
            </form>
          </section>
          <section className="card grid gap-1" aria-label="Ton pseudo">
            <p className="eyebrow">Ton pseudo</p>
            <p className="text-xl font-bold break-all">{username}</p>
            <p className="text-sm text-zinc-500">
              Donne-le à tes amis pour qu&apos;ils t&apos;invitent.{" "}
              <Link href="/settings#pseudo" className="underline">
                Le changer
              </Link>
            </p>
          </section>
        </div>
      </div>

      {data && data.rooms.length > 0 && (
        <section className="grid gap-3" aria-labelledby="mes-salons">
          <h2 id="mes-salons" className="text-2xl font-bold">
            Mes salons ouverts
          </h2>
          <ul className="card grid divide-y divide-zinc-200 p-0 dark:divide-zinc-800">
            {data.rooms.map((r) => (
              <li key={r.code}>
                <Link
                  href={`/salons/${r.code}`}
                  className="flex flex-wrap items-center justify-between gap-3 px-5 py-3 hover:bg-[var(--soft)]"
                >
                  <span className="font-semibold">
                    {r.title} <span className="font-normal text-zinc-500">· chez {r.host}</span>
                  </span>
                  <span className="text-sm text-zinc-500">
                    {r.players} joueur{r.players > 1 ? "s" : ""} · {STATUS_LABELS[r.status]}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}
