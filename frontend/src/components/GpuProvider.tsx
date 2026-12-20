"use client";

import { useCallback, useState } from "react";

import { api, type AIConnection, type CloudOverview, type GpuOptions } from "@/lib/api";
import {
  CLOUD_STATUS,
  cloudBusy,
  formatEur,
  formatMinutes,
  gpuEstimate,
  gpuFits,
  gpuSessionOf,
} from "@/lib/cloud";
import { usePolling, useResource } from "@/lib/useResource";

const input =
  "min-w-0 rounded-lg border border-zinc-300 px-3 py-1.5 text-sm dark:border-zinc-700 dark:bg-zinc-900";
const CUSTOM = "__autre__";

/**
 * Champs du fournisseur « Grand modèle open source sur GPU OVH » (GPU-03) : modèle (avec sa
 * taille), GPU parmi ceux autorisés ou choix automatique, durée ; prix à l'heure et démarrage
 * estimés.
 */
export function GpuProviderFields({
  model,
  options,
  disabled,
  onModel,
  onOptions,
}: {
  model: string;
  options: GpuOptions;
  disabled: boolean;
  onModel: (model: string) => void;
  onOptions: (options: GpuOptions) => void;
}) {
  const { data: cloud, error } = useResource(api.cloud);
  const known = cloud?.gpu_models.find((m) => m.repo.toLowerCase() === model.toLowerCase());
  const [custom, setCustom] = useState(() => model !== "" && !known && cloud !== null);
  // Modèle dont on demande la taille (un dépôt saisi à la main : quand on quitte le champ).
  const [checked, setChecked] = useState(model);
  const fetchPlan = useCallback(() => api.gpuPlan(checked, options.flavor), [checked, options.flavor]);
  const plan = useResource(fetchPlan);

  if (error) return <p className="text-sm text-red-600">{error}</p>;
  if (!cloud) return <p className="text-sm text-zinc-500">Chargement du catalogue…</p>;
  const allowed = cloud.gpu_flavors.filter((f) => f.allowed);
  const isCustom = custom || (!known && model !== "");
  const p = plan.data;

  return (
    <div className="grid gap-2">
      {!cloud.gpu_ready && (
        <p className="text-sm text-amber-600">
          Sessions GPU non configurées sur le serveur (OVH_GPU_IMAGE_ID, voir docs/DEPLOIEMENT.md).
        </p>
      )}
      <label className="grid gap-1 text-sm" htmlFor="gpu-model">
        Modèle
        <select
          id="gpu-model"
          value={isCustom ? CUSTOM : (known?.repo ?? "")}
          disabled={disabled}
          onChange={(e) => {
            if (e.target.value === CUSTOM) {
              setCustom(true);
              return;
            }
            setCustom(false);
            onModel(e.target.value);
            setChecked(e.target.value);
          }}
          className={input}
        >
          {cloud.gpu_models.map((m) => (
            <option key={m.repo} value={m.repo}>
              {m.label} · {m.params_b.toLocaleString("fr-FR")} Md de paramètres ·{" "}
              {m.weights_gb.toLocaleString("fr-FR")} Go
            </option>
          ))}
          <option value={CUSTOM}>Autre modèle Hugging Face…</option>
        </select>
      </label>
      {isCustom && (
        <label className="grid gap-1 text-sm" htmlFor="gpu-model-repo">
          Dépôt Hugging Face (organisation/nom)
          <input
            id="gpu-model-repo"
            value={model}
            spellCheck={false}
            placeholder="ex. Qwen/Qwen3-14B"
            disabled={disabled}
            onChange={(e) => onModel(e.target.value.trim())}
            onBlur={() => setChecked(model)}
            className={`${input} font-mono`}
          />
        </label>
      )}
      <div className="flex flex-wrap items-end gap-2">
        <label className="grid gap-1 text-sm" htmlFor="gpu-flavor">
          GPU
          <select
            id="gpu-flavor"
            value={options.flavor}
            disabled={disabled}
            onChange={(e) => onOptions({ ...options, flavor: e.target.value })}
            className={input}
          >
            <option value="auto">Automatique : le moins cher qui peut porter le modèle</option>
            {allowed.map((f) => (
              <option key={f.name} value={f.name} disabled={!gpuFits(f, known)}>
                {f.label} · {formatEur(f.eur_per_hour)}/h{gpuFits(f, known) ? "" : " (trop petit)"}
              </option>
            ))}
            {options.flavor !== "auto" && !allowed.some((f) => f.name === options.flavor) && (
              <option value={options.flavor}>{options.flavor} (plus autorisé)</option>
            )}
          </select>
        </label>
        <label className="grid gap-1 text-sm" htmlFor="gpu-hours">
          Durée d&apos;une session (heures)
          <input
            id="gpu-hours"
            type="number"
            min={1}
            max={cloud.gpu_max_hours}
            value={options.hours}
            disabled={disabled}
            onChange={(e) => onOptions({ ...options, hours: Number(e.target.value) })}
            className={`${input} w-24`}
          />
        </label>
      </div>
      <p className="text-xs text-zinc-500">
        GPU proposés : ceux que tu autorises dans « Instances OVH » plus bas. Prix OVH HT relevés le{" "}
        {new Date(cloud.prices_date).toLocaleDateString("fr-FR")}.
      </p>
      {plan.loading && <p className="text-sm text-zinc-500">Calcul de l&apos;estimation…</p>}
      {p && !plan.loading && (
        <div className="rounded-lg bg-zinc-50 p-2 text-sm dark:bg-zinc-900" aria-live="polite">
          <p>
            {p.weights_gb !== null
              ? `Taille : ${p.weights_gb.toLocaleString("fr-FR")} Go de poids, environ ${p.need_gb} Go de mémoire GPU nécessaires.`
              : "Taille inconnue (dépôt introuvable ou sans fichiers .safetensors)."}
          </p>
          {p.error ? (
            <p className="text-red-600">{p.error}</p>
          ) : (
            p.eur_per_hour !== null && (
              <>
                <p>
                  GPU {p.auto ? "choisi automatiquement" : "choisi"} : <strong>{p.flavor_label}</strong> ·{" "}
                  <strong>{formatEur(p.eur_per_hour)} de l&apos;heure</strong>
                </p>
                <p>
                  Mise en marche (création, téléchargement des poids, chargement) : environ{" "}
                  <strong>{formatMinutes(p.start_minutes)}</strong>
                  {p.start_eur !== null && `, soit ${formatEur(p.start_eur)}`}.
                </p>
                <p>
                  Session de {options.hours} h :{" "}
                  {formatEur(gpuEstimate(options.hours, p.eur_per_hour, p.start_minutes))} au plus.
                </p>
              </>
            )
          )}
        </div>
      )}
    </div>
  );
}

/** Lancement, suivi et arrêt de la session d'une connexion « ovh_gpu » enregistrée. */
export function GpuSessionControls({ connection }: { connection: AIConnection }) {
  const { data, error, reload } = useResource(api.cloud);
  usePolling(Boolean(data && cloudBusy(data.jobs)), reload, 4000);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const act = async (action: () => Promise<unknown>) => {
    setBusy(true);
    setMessage(null);
    try {
      await action();
    } catch (e) {
      setMessage(e instanceof Error ? e.message : String(e));
    }
    setBusy(false);
    reload();
  };

  if (error) return <p className="text-sm text-red-600">{error}</p>;
  if (!data) return null;
  const job = gpuSessionOf(data.jobs, connection.id);
  const hours = connection.options?.hours ?? 1;
  return (
    <div className="mt-2 grid gap-1 border-t border-zinc-200 pt-2 text-sm dark:border-zinc-800">
      <SessionStatus data={data} job={job} />
      <div className="flex flex-wrap gap-2">
        {!job && (
          <button
            type="button"
            disabled={busy || !data.gpu_ready}
            onClick={() => act(() => api.startGpuSession({ connection_id: connection.id, hours }))}
            className="btn btn-sm"
          >
            Démarrer la session ({hours} h)
          </button>
        )}
        {job?.status === "proposed" && (
          <>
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
          </>
        )}
        {job && ["pending", "creating", "running"].includes(job.status) && (
          <button
            type="button"
            disabled={busy}
            onClick={() => act(() => api.stopCloudJob(job.id))}
            className="btn btn-sm"
          >
            Arrêter la session
          </button>
        )}
      </div>
      {message && <p className="text-red-600">{message}</p>}
    </div>
  );
}

function SessionStatus({ data, job }: { data: CloudOverview; job: ReturnType<typeof gpuSessionOf> }) {
  if (!job) {
    return (
      <p className="text-zinc-500">
        Session arrêtée. Une IA qui a besoin de ce modèle la demandera elle-même
        {data.auto_approve
          ? ` (lancée sans te demander jusqu'à ${formatEur(data.auto_max_eur)}).`
          : " : tu devras la valider."}
      </p>
    );
  }
  const flavor = data.gpu_flavors.find((f) => f.name === job.flavor);
  return (
    <p>
      Session {CLOUD_STATUS[job.status]}
      {flavor && ` sur ${flavor.label}`} · estimée {formatEur(job.estimate_eur)} au plus
      {job.status === "creating" && ` · démarrage prévu en ${formatMinutes(job.start_minutes)} au plus`}
      {job.status === "running" && " · le modèle répond : tes IA peuvent l'utiliser"}
      {job.reason && <span className="block text-zinc-500">Demandée par une IA : {job.reason}</span>}
    </p>
  );
}
