"use client";

import { type FormEvent, useState } from "react";

import { api, type CloudJob } from "@/lib/api";
import { CLOUD_STATUS, cloudBusy, formatEur, gpuEstimate } from "@/lib/cloud";
import { usePolling, useResource } from "@/lib/useResource";

const input =
  "min-w-0 rounded-lg border border-zinc-300 px-3 py-1.5 text-sm dark:border-zinc-700 dark:bg-zinc-900";

/** Instances OVH jetables pour les scripts de l'IA (INS-*), réservées à l'administrateur. */
export function CloudSettingsSection() {
  const { data, error, reload } = useResource(api.cloud);
  usePolling(Boolean(data && cloudBusy(data.jobs)), reload, 4000);
  const [script, setScript] = useState("print('Bonjour depuis une instance OVH')");
  const [minutes, setMinutes] = useState(2);
  const [packages, setPackages] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setMessage(null);
    try {
      await api.startCloudJob({ script, minutes, packages });
      reload();
    } catch (e) {
      setMessage(e instanceof Error ? e.message : String(e));
    }
    setBusy(false);
  };

  return (
    <section className="sheet">
      <h2 className="sheet-title">Instances OVH jetables (administrateur)</h2>
      <p className="text-sm text-zinc-600 dark:text-zinc-400">
        Un script de l&apos;IA tourne sur une instance OVH créée pour lui, sans réseau, puis supprimée. Rien
        ne tourne sur ton serveur. Réservé à ton compte tant qu&apos;il n&apos;y a pas de paiement.
      </p>
      {error && <p className="text-sm text-red-600">{error}</p>}
      {data && (
        <>
          <p className="text-sm">
            {data.ready
              ? `Fournisseur : ${data.provider === "fake" ? "simulation (aucune instance réelle)" : `OVH, région ${data.region}`} · ${formatEur(data.eur_per_hour)} de l'heure`
              : "Non configuré : renseigne CLOUD_PROVIDER et les clés OVH dans backend/.env (voir docs/DEPLOIEMENT.md)."}
          </p>
          <p className="text-sm">
            Dépensé ce mois-ci : {formatEur(data.month_spent_eur)} sur {formatEur(data.monthly_cap_eur)} au
            plus.
          </p>
          {data.ready && (
            <form onSubmit={submit} className="grid gap-2">
              <label className="grid gap-1 text-sm" htmlFor="cloud-script">
                Script Python d&apos;essai
                <textarea
                  id="cloud-script"
                  rows={4}
                  value={script}
                  onChange={(e) => setScript(e.target.value)}
                  className={`${input} font-mono`}
                />
              </label>
              <label className="flex items-center gap-2 text-sm" htmlFor="cloud-minutes">
                Durée maximale (minutes)
                <input
                  id="cloud-minutes"
                  type="number"
                  min={1}
                  max={data.max_minutes}
                  value={minutes}
                  onChange={(e) => setMinutes(Number(e.target.value))}
                  className={`${input} w-20`}
                />
              </label>
              <fieldset className="flex flex-wrap gap-3 text-sm">
                <legend className="mb-1">Bibliothèques</legend>
                {data.packages.map((p) => (
                  <label key={p} className="flex items-center gap-1">
                    <input
                      type="checkbox"
                      checked={packages.includes(p)}
                      onChange={(e) =>
                        setPackages(e.target.checked ? [...packages, p] : packages.filter((x) => x !== p))
                      }
                    />
                    {p}
                  </label>
                ))}
              </fieldset>
              <p className="text-sm text-zinc-600 dark:text-zinc-400">
                Coût estimé : {formatEur(((minutes + 3) / 60) * data.eur_per_hour)} au plus (démarrage
                compris).
              </p>
              <div>
                <button type="submit" disabled={busy || !script.trim()} className="btn btn-sm">
                  Lancer sur une instance
                </button>
              </div>
              {message && <p className="text-sm text-red-600">{message}</p>}
            </form>
          )}
          <GpuForm
            ready={data.gpu_ready}
            eurPerHour={data.gpu_eur_per_hour}
            maxHours={data.gpu_max_hours}
            onStarted={reload}
          />
          {data.jobs.length > 0 && (
            <ul className="grid gap-2">
              {data.jobs.map((job) => (
                <JobItem key={job.id} job={job} onChange={reload} />
              ))}
            </ul>
          )}
        </>
      )}
    </section>
  );
}

function GpuForm({
  ready,
  eurPerHour,
  maxHours,
  onStarted,
}: {
  ready: boolean;
  eurPerHour: number;
  maxHours: number;
  onStarted: () => void;
}) {
  const [model, setModel] = useState("openai/gpt-oss-120b");
  const [hours, setHours] = useState(1);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  if (!ready) {
    return (
      <p className="text-sm text-zinc-600 dark:text-zinc-400">
        Session GPU : non configurée (OVH_GPU_FLAVOR_ID et OVH_GPU_IMAGE_ID dans backend/.env).
      </p>
    );
  }
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setMessage(null);
    try {
      await api.startGpuSession({ model: model.trim(), hours });
      onStarted();
    } catch (e) {
      setMessage(e instanceof Error ? e.message : String(e));
    }
    setBusy(false);
  };
  return (
    <form onSubmit={submit} className="grid gap-2 border-t border-zinc-200 pt-3 dark:border-zinc-800">
      <h3 className="font-semibold">Session GPU (grosse IA open source)</h3>
      <p className="text-sm text-zinc-600 dark:text-zinc-400">
        Loue une instance GPU, y lance le modèle, puis ajoute la connexion « Session GPU OVH » à tes IA le
        temps de la session. Démarrage : 10 à 40 minutes selon la taille du modèle, payées aussi.
      </p>
      <label className="grid gap-1 text-sm" htmlFor="gpu-model">
        Modèle (Hugging Face)
        <input
          id="gpu-model"
          value={model}
          onChange={(e) => setModel(e.target.value)}
          className={`${input} font-mono`}
        />
      </label>
      <label className="flex items-center gap-2 text-sm" htmlFor="gpu-hours">
        Durée (heures)
        <input
          id="gpu-hours"
          type="number"
          min={1}
          max={maxHours}
          value={hours}
          onChange={(e) => setHours(Number(e.target.value))}
          className={`${input} w-20`}
        />
      </label>
      <p className="text-sm text-zinc-600 dark:text-zinc-400">
        Coût estimé : {formatEur(gpuEstimate(hours, eurPerHour))} au plus ({formatEur(eurPerHour)} de
        l&apos;heure).
      </p>
      <div>
        <button type="submit" disabled={busy || !model.trim()} className="btn btn-sm">
          Démarrer la session GPU
        </button>
      </div>
      {message && <p className="text-sm text-red-600">{message}</p>}
    </form>
  );
}

function JobItem({ job, onChange }: { job: CloudJob; onChange: () => void }) {
  const [busy, setBusy] = useState(false);
  const live = job.status === "pending" || job.status === "creating" || job.status === "running";
  return (
    <li className="rounded-lg border border-zinc-200 p-2 text-sm dark:border-zinc-800">
      <p>
        {job.purpose === "gpu" ? `Session GPU ${job.model}` : `Tâche ${job.id}`} · {CLOUD_STATUS[job.status]}{" "}
        · {job.cost_eur === null ? `estimé ${formatEur(job.estimate_eur)}` : formatEur(job.cost_eur)}
      </p>
      {job.purpose === "gpu" && job.endpoint && job.status === "running" && (
        <p>Prête : connexion « Session GPU OVH » ajoutée à tes IA ({job.endpoint}).</p>
      )}
      {job.purpose === "gpu" && live && (
        <button
          type="button"
          disabled={busy}
          onClick={async () => {
            setBusy(true);
            await api.stopCloudJob(job.id).catch(() => undefined);
            setBusy(false);
            onChange();
          }}
          className="btn btn-sm mt-1"
        >
          Arrêter la session
        </button>
      )}
      {job.error && <p className="text-red-600">{job.error}</p>}
      {job.result && (
        <details>
          <summary>Résultat (code {job.result.exit_code})</summary>
          <pre className="mt-1 max-h-60 overflow-auto whitespace-pre-wrap font-mono text-xs">
            {job.result.stdout || "(rien d'affiché)"}
            {job.result.stderr && `\n--- erreurs ---\n${job.result.stderr}`}
          </pre>
          {Object.keys(job.result.files).length > 0 && (
            <p>Fichiers produits : {Object.keys(job.result.files).join(", ")}</p>
          )}
        </details>
      )}
    </li>
  );
}
