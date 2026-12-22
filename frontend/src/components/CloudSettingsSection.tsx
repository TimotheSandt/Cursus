"use client";

import { type FormEvent, useState } from "react";

import { api, type CloudJob, type CloudOverview } from "@/lib/api";
import { CLOUD_STATUS, cloudBusy, formatEur } from "@/lib/cloud";
import { usePolling, useResource } from "@/lib/useResource";

const input =
  "min-w-0 rounded-lg border border-zinc-300 px-3 py-1.5 text-sm dark:border-zinc-700 dark:bg-zinc-900";

/** Instances OVH jetables pour les scripts de l'IA (INS-*), réservées à l'administrateur. */
export function CloudSettingsSection() {
  const { data, error, reload, setData } = useResource(api.cloud);
  usePolling(Boolean(data && cloudBusy(data.jobs)), reload, 4000);
  const [script, setScript] = useState("print('Bonjour depuis une instance OVH')");
  const [minutes, setMinutes] = useState(2);
  const [packages, setPackages] = useState<string[]>([]);
  const [gpu, setGpu] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setMessage(null);
    try {
      await api.startCloudJob({ script, minutes, packages, ...(gpu ? { gpu_flavor: gpu } : {}) });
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
              <label className="flex items-center gap-2 text-sm" htmlFor="cloud-gpu">
                Instance
                <select
                  id="cloud-gpu"
                  value={gpu}
                  onChange={(e) => {
                    setGpu(e.target.value);
                    setPackages((list) => list.filter((p) => data.packages.includes(p)));
                  }}
                  className={input}
                >
                  <option value="">Processeur (CPU) · {formatEur(data.eur_per_hour)}/h</option>
                  {data.gpu_ready &&
                    data.gpu_flavors
                      .filter((f) => f.allowed)
                      .map((f) => (
                        <option key={f.name} value={f.name}>
                          GPU, calcul en parallèle : {f.label} · {formatEur(f.eur_per_hour)}/h
                        </option>
                      ))}
                </select>
              </label>
              <fieldset className="flex flex-wrap gap-3 text-sm">
                <legend className="mb-1">Bibliothèques</legend>
                {[...data.packages, ...(gpu ? data.gpu_packages : [])].map((p) => (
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
                Coût estimé : {formatEur(jobEstimate(data, minutes, gpu))} au plus (démarrage
                {gpu ? " et installation" : ""} compris).
              </p>
              <div>
                <button type="submit" disabled={busy || !script.trim()} className="btn btn-sm">
                  Lancer sur une instance
                </button>
              </div>
              {message && <p className="text-sm text-red-600">{message}</p>}
            </form>
          )}
          <Preferences key={String(data.auto_approve) + data.auto_max_eur} data={data} onSaved={setData} />
          <p className="text-sm text-zinc-600 dark:text-zinc-400">
            Session GPU (grand modèle open source) : ajoute le fournisseur « Grand modèle open source sur GPU
            OVH » dans tes IA ci-dessus.
            {!data.gpu_ready && " Non configurée sur le serveur (OVH_GPU_IMAGE_ID dans backend/.env)."}
          </p>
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

/** GPU que les sessions peuvent louer, et validation automatique des demandes des IA. */
function Preferences({ data, onSaved }: { data: CloudOverview; onSaved: (data: CloudOverview) => void }) {
  const [flavors, setFlavors] = useState(() => data.gpu_flavors.filter((f) => f.allowed).map((f) => f.name));
  const [auto, setAuto] = useState(data.auto_approve);
  const [max, setMax] = useState(data.auto_max_eur);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setMessage(null);
    try {
      onSaved(
        await api.saveCloudPreferences({ gpu_flavors: flavors, auto_approve: auto, auto_max_eur: max }),
      );
      setMessage("Enregistré.");
    } catch (e) {
      setMessage(e instanceof Error ? e.message : String(e));
    }
    setBusy(false);
  };

  return (
    <form onSubmit={submit} className="grid gap-2 border-t border-zinc-200 pt-3 dark:border-zinc-800">
      <fieldset className="grid gap-1 text-sm">
        <legend className="mb-1 font-semibold">GPU autorisés pour les sessions</legend>
        <p className="text-zinc-600 dark:text-zinc-400">
          Seuls ces GPU sont proposés dans le fournisseur « Grand modèle open source sur GPU OVH », et le
          choix automatique prend le moins cher d&apos;entre eux qui peut porter le modèle.
        </p>
        {data.gpu_flavors.map((f) => (
          <label key={f.name} className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={flavors.includes(f.name)}
              onChange={(e) =>
                setFlavors(e.target.checked ? [...flavors, f.name] : flavors.filter((x) => x !== f.name))
              }
            />
            {f.label} · {formatEur(f.eur_per_hour)} de l&apos;heure
          </label>
        ))}
      </fieldset>
      <fieldset className="grid gap-1 text-sm">
        <legend className="mb-1 font-semibold">Instances demandées par une IA</legend>
        <p className="text-zinc-600 dark:text-zinc-400">
          Une IA peut demander une instance pour lancer un script : surtout sur processeur, plus rarement sur
          un GPU autorisé pour un calcul en parallèle. Les sessions de modèles sur GPU, elles, se lancent
          seulement par toi.
        </p>
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={auto} onChange={(e) => setAuto(e.target.checked)} />
          Validation automatique
        </label>
        {auto && (
          <label className="flex items-center gap-2" htmlFor="cloud-auto-max">
            jusqu&apos;à
            <input
              id="cloud-auto-max"
              type="number"
              min={0}
              step={0.5}
              value={max}
              onChange={(e) => setMax(Number(e.target.value))}
              className={`${input} w-24`}
            />
            € HT par instance (au-delà, l&apos;IA te demande)
          </label>
        )}
        <p className="text-zinc-600 dark:text-zinc-400">
          Sans validation automatique, chaque demande s&apos;affiche en haut de l&apos;écran avec sa raison et
          son coût estimé ; l&apos;IA attend ta réponse (une heure au plus).
        </p>
      </fieldset>
      <div className="flex items-center gap-2">
        <button type="submit" disabled={busy} className="btn btn-sm">
          Enregistrer
        </button>
        {message && <span className="text-sm">{message}</span>}
      </div>
    </form>
  );
}

function jobEstimate(data: CloudOverview, minutes: number, gpu: string): number {
  const flavor = data.gpu_flavors.find((f) => f.name === gpu);
  return flavor
    ? ((minutes + data.gpu_setup_minutes) / 60) * flavor.eur_per_hour
    : ((minutes + 3) / 60) * data.eur_per_hour;
}

function JobItem({ job, onChange }: { job: CloudJob; onChange: () => void }) {
  const [busy, setBusy] = useState(false);
  const live = job.status === "pending" || job.status === "creating" || job.status === "running";
  const act = async (action: () => Promise<unknown>) => {
    setBusy(true);
    await action().catch(() => undefined);
    setBusy(false);
    onChange();
  };
  return (
    <li className="rounded-lg border border-zinc-200 p-2 text-sm dark:border-zinc-800">
      <p>
        {job.purpose === "gpu"
          ? `Session GPU ${job.model}`
          : `Tâche ${job.id}${job.flavor ? ` sur GPU ${job.flavor}` : ""}`}{" "}
        · {CLOUD_STATUS[job.status]} ·{" "}
        {job.cost_eur === null ? `estimé ${formatEur(job.estimate_eur)}` : formatEur(job.cost_eur)}
      </p>
      {job.reason && <p className="text-zinc-500">Demandée par une IA : {job.reason}</p>}
      {job.purpose === "gpu" && job.endpoint && job.status === "running" && (
        <p>Prête : le fournisseur GPU de tes IA passe par {job.endpoint}.</p>
      )}
      {job.status === "proposed" && (
        <span className="mt-1 flex gap-2">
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
        </span>
      )}
      {job.purpose === "gpu" && live && (
        <button
          type="button"
          disabled={busy}
          onClick={() => act(() => api.stopCloudJob(job.id))}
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
