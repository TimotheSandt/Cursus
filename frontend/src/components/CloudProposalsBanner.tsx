"use client";

import { useState } from "react";

import { api, type CloudJob } from "@/lib/api";
import { formatEur, formatMinutes } from "@/lib/cloud";
import { usePolling, useResource } from "@/lib/useResource";

/**
 * Demandes d'instances faites par une IA (INS-06), à valider ou refuser par l'administrateur.
 * Affiché en haut de chaque page ; vérifié toutes les 15 secondes.
 */
export function CloudProposalsBanner() {
  const { data, reload } = useResource(api.cloudProposals);
  usePolling(true, reload, 15000);
  if (!data || data.length === 0) return null;
  return (
    <div role="region" aria-label="Demandes des IA à valider" className="grid gap-2">
      {data.map((job) => (
        <Proposal key={job.id} job={job} onDone={reload} />
      ))}
    </div>
  );
}

function Proposal({ job, onDone }: { job: CloudJob; onDone: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const act = async (action: () => Promise<unknown>) => {
    setBusy(true);
    setError(null);
    try {
      await action();
      onDone();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
    setBusy(false);
  };
  const what =
    job.purpose === "gpu"
      ? `une session GPU ${job.model ?? ""} de ${Math.round(job.minutes / 60)} h (démarrage ${formatMinutes(job.start_minutes)} au plus)`
      : job.flavor
        ? `une instance GPU (${job.flavor}) pour un calcul en parallèle (${job.minutes} min au plus)`
        : `une instance pour un script (${job.minutes} min au plus)`;
  return (
    <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm dark:border-amber-700 dark:bg-amber-950">
      <p>
        <strong>Une IA demande {what}</strong> · coût estimé {formatEur(job.estimate_eur)} au plus.
      </p>
      {job.reason && <p className="text-zinc-600 dark:text-zinc-400">{job.reason}</p>}
      <div className="mt-2 flex gap-2">
        <button
          type="button"
          disabled={busy}
          onClick={() => act(() => api.approveCloudJob(job.id))}
          className="btn btn-sm"
        >
          Valider
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={() => act(() => api.rejectCloudJob(job.id))}
          className="btn btn-sm"
        >
          Refuser
        </button>
      </div>
      {error && <p className="text-red-600">{error}</p>}
    </div>
  );
}
