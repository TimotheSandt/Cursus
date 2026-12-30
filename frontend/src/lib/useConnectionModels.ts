"use client";

import { useEffect, useState } from "react";
import { api, type ProviderModels, type TokenPrice } from "./api";
import { orderedModels } from "./models";

// Listes déjà lues, par connexion : partagées entre les champs de la page.
const fetched = new Map<number, ProviderModels>();
// Lectures en cours : plusieurs champs sur la même connexion n'en font qu'une.
const pending = new Map<number, Promise<ProviderModels>>();

function read(connectionId: number): Promise<ProviderModels> {
  const running = pending.get(connectionId);
  if (running) return running;
  const started = api.connectionModels(connectionId).finally(() => pending.delete(connectionId));
  pending.set(connectionId, started);
  return started;
}

/**
 * Modèles et prix d'une connexion. La liste du fournisseur se lit toute seule (le serveur la garde
 * quelques heures) ; si elle manque, les modèles connus restent proposés.
 */
export function useConnectionModels(
  connectionId: number | undefined,
  known: string[],
): {
  models: string[];
  prices: Record<string, TokenPrice>;
  /** Prix lus (ou lecture ratée) : avant, « prix inconnu » serait faux. */
  ready: boolean;
  /** Redemande la liste au fournisseur ; lève une erreur lisible en cas d'échec. */
  reload: () => Promise<number>;
} {
  const [loaded, setLoaded] = useState<ProviderModels | undefined>(() =>
    connectionId === undefined ? undefined : fetched.get(connectionId),
  );

  useEffect(() => {
    if (connectionId === undefined) return;
    let cancelled = false;
    read(connectionId).then(
      (result) => {
        if (!result.error) fetched.set(connectionId, result);
        if (!cancelled) setLoaded(result);
      },
      () => undefined, // « ↻ Modèles » montre l'erreur
    );
    return () => {
      cancelled = true;
    };
  }, [connectionId]);

  return {
    models: orderedModels(known, loaded),
    prices: loaded?.prices ?? {},
    ready: loaded !== undefined,
    reload: async () => {
      if (connectionId === undefined) return 0;
      const result = await api.connectionModels(connectionId, true);
      if (result.error) throw new Error(`Liste du fournisseur indisponible : ${result.error}`);
      fetched.set(connectionId, result);
      setLoaded(result);
      return result.models.length;
    },
  };
}
