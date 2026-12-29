"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "./api";
import { isPreparation, type Preparation, type QuizRequest, requestKey } from "./culture";
import { useResetOnHide } from "./useResource";

const POLL_MS = 2500;

/**
 * Lance une partie de culture G et l'ouvre quand elle est prête (CUL-14). Quand l'IA doit
 * écrire des questions, la partie se prépare en arrière-plan et on la suit ; `known` : celle
 * que le serveur dit en cours, reprise en revenant sur la page.
 */
export function useQuizStart(known: Preparation | null = null) {
  const router = useRouter();
  // Demande envoyée, pas encore de réponse.
  const [sending, setSending] = useState<QuizRequest | null>(null);
  const [mine, setMine] = useState<Preparation | null>(null);
  // Dernière préparation terminée : `known` peut encore la dire en cours.
  const [ended, setEnded] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const visit = useRef(0);
  // Au retour sur la page (gardée par Next), la partie lancée n'est plus « en préparation » ;
  // une préparation en arrière-plan est retrouvée par `known`.
  useResetOnHide(() => {
    visit.current += 1;
    setSending(null);
    setMine(null);
    setError(null);
  });

  const preparing = mine ?? (known && known.preparation_id !== ended ? known : null);
  const id = preparing?.preparation_id ?? null;

  useEffect(() => {
    if (id === null) return;
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    const end = (message: string | null) => {
      setEnded(id);
      setMine(null);
      setError(message);
    };
    const check = () => {
      api.getPreparation(id).then(
        (p) => {
          if (stopped) return;
          if (p.status === "running") timer = setTimeout(check, POLL_MS);
          else {
            end(p.error);
            if (p.quiz_id !== null) router.push(`/culture/partie/${p.quiz_id}`);
          }
        },
        (e: unknown) => {
          if (stopped) return;
          // Coupure passagère (réseau, proxy) : la préparation continue sur le serveur.
          if (e instanceof ApiError && (e.status === 0 || e.status >= 500))
            timer = setTimeout(check, POLL_MS);
          else end(e instanceof Error ? e.message : String(e));
        },
      );
    };
    check();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [id, router]);

  const start = (body: QuizRequest) => {
    const started = visit.current;
    setSending(body);
    setError(null);
    api.createQuiz(body).then(
      (out) => {
        if (visit.current !== started) return;
        if (isPreparation(out)) {
          setSending(null);
          setMine(out);
        } else router.push(`/culture/partie/${out.id}`);
      },
      (e: unknown) => {
        if (visit.current !== started) return;
        setSending(null);
        setError(e instanceof Error ? e.message : String(e));
      },
    );
  };

  const current = sending ?? preparing;
  return { start, preparing, busy: current ? requestKey(current) : null, error };
}
