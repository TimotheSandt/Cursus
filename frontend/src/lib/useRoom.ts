"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "./api";
import { nextPoll, type Room } from "./rooms";

const RETRY_MS = 2000;

/** `deadline` : fin de la phase à l'horloge de ce navigateur (performance.now). */
export type LiveRoom = { room: Room; deadline: number | null };

/**
 * État d'un salon, relu en continu tant que la page est ouverte. `send` envoie une action
 * (réponse, lancer…) dont la réponse est le nouvel état.
 */
export function useRoom(code: string) {
  const [live, setLive] = useState<LiveRoom | null>(null);
  // Refus du serveur : pas dans le salon (403), salon fermé (404)…
  const [refused, setRefused] = useState<ApiError | null>(null);
  const [offline, setOffline] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  // Une réponse partie avant une autre déjà appliquée est périmée.
  const sent = useRef(0);
  const applied = useRef(0);

  const track = useCallback(async (request: Promise<Room>): Promise<Room> => {
    const id = ++sent.current;
    const room = await request;
    if (id > applied.current) {
      applied.current = id;
      const deadline = room.remaining_ms === null ? null : performance.now() + room.remaining_ms;
      setLive({ room, deadline });
      setRefused(null);
    }
    return room;
  }, []);

  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    const poll = () => {
      track(api.getRoom(code)).then(
        (room) => {
          if (stopped) return;
          setOffline(false);
          timer = setTimeout(poll, nextPoll(room));
        },
        (e: unknown) => {
          if (stopped) return;
          if (e instanceof ApiError && e.status >= 400 && e.status < 500) {
            setRefused(e);
            return;
          }
          setOffline(true);
          timer = setTimeout(poll, RETRY_MS);
        },
      );
    };
    poll();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [code, track, version]);

  const send = useCallback(
    (request: Promise<Room>) => {
      setError(null);
      return track(request).then(
        () => true,
        (e: unknown) => {
          setError(e instanceof Error ? e.message : String(e));
          return false;
        },
      );
    },
    [track],
  );

  /** Relance la lecture (après avoir rejoint le salon). */
  const restart = useCallback(() => {
    setRefused(null);
    setVersion((v) => v + 1);
  }, []);

  return { live, refused, offline, error, send, restart };
}
