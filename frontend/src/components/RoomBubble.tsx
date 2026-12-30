"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { roomToRejoin, type RoomSummary, STATUS_LABELS } from "@/lib/rooms";
import { usePolling } from "@/lib/useResource";

/**
 * Bulle en bas à gauche pour revenir au salon qu'on a quitté des yeux (l'assistant est à droite).
 * Relue à chaque changement de page, puis régulièrement tant qu'un salon est actif.
 */
export function RoomBubble({ pathname }: { pathname: string }) {
  const [rooms, setRooms] = useState<RoomSummary[]>([]);
  const [tick, setTick] = useState(0);
  const room = roomToRejoin(rooms, pathname);

  useEffect(() => {
    let cancelled = false;
    // En cas d'échec, on garde ce qu'on savait : la bulle n'est qu'un raccourci.
    api.getRooms().then(
      (overview) => !cancelled && setRooms(overview.rooms),
      () => undefined,
    );
    return () => {
      cancelled = true;
    };
  }, [pathname, tick]);
  usePolling(
    room !== null,
    useCallback(() => {
      if (!document.hidden) setTick((n) => n + 1);
    }, []),
    10_000,
  );

  if (!room) return null;
  return (
    <Link
      href={`/salons/${room.code}`}
      className="btn btn-rust fixed bottom-24 left-5 z-10 max-w-[60vw] rounded-full px-4 py-3 shadow-lg md:bottom-6"
      aria-label={`Revenir au salon « ${room.title} », ${STATUS_LABELS[room.status]}`}
    >
      <span aria-hidden>🎮</span>
      <span className="grid min-w-0 text-left leading-tight">
        <span>Revenir au salon</span>
        <span className="truncate text-xs font-normal">{STATUS_LABELS[room.status]}</span>
      </span>
    </Link>
  );
}
