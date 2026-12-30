"use client";

import { useCallback, useState, type FormEvent } from "react";
import { api } from "@/lib/api";
import { type AdminLoginService, SETUP_STEPS } from "@/lib/loginServices";
import { useResource } from "@/lib/useResource";
import { CopyLine } from "./ClaudeSteps";
import { ErrorBox } from "./ErrorBox";
import { ServiceIcon } from "./ServiceIcon";

/** Espace admin : services de connexion (ACC-10). Un service configuré apparaît aussitôt. */
export function AdminLoginServices() {
  const { data, error, reload, setData } = useResource(useCallback(() => api.adminLoginServices(), []));
  return (
    <section className="card grid gap-3">
      <h2 className="text-xl font-bold">Connexion avec un service</h2>
      <p className="text-sm text-zinc-500">
        Le bouton d&apos;un service apparaît sur la page de connexion dès qu&apos;il est configuré ici.
      </p>
      {error && <ErrorBox message={error} onRetry={reload} />}
      <div className="divide-y divide-zinc-200 dark:divide-zinc-800">
        {data?.map((s) => (
          <ServiceForm key={s.kind} service={s} onChange={setData} />
        ))}
      </div>
    </section>
  );
}

function ServiceForm({
  service: s,
  onChange,
}: {
  service: AdminLoginService;
  onChange: (services: AdminLoginService[]) => void;
}) {
  const [clientId, setClientId] = useState(s.client_id ?? "");
  const [secret, setSecret] = useState("");
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = async (action: () => Promise<AdminLoginService[]>) => {
    setBusy(true);
    setSaved(false);
    setError(null);
    try {
      onChange(await action());
      setSecret("");
      return true;
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      return false;
    } finally {
      setBusy(false);
    }
  };
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const access = { client_id: clientId.trim(), secret: secret.trim() || undefined };
    if (await run(() => api.adminSaveLoginService(s.kind, access))) setSaved(true);
  };
  const remove = async () => {
    const who =
      s.accounts > 0
        ? ` ${s.accounts > 1 ? `${s.accounts} comptes l'utilisent` : "1 compte l'utilise"} : sans mot de passe, il leur faudra un lien de nouveau mot de passe.`
        : "";
    if (!window.confirm(`Retirer la connexion avec ${s.label} ?${who}`)) return;
    if (await run(() => api.adminRemoveLoginService(s.kind))) setClientId("");
  };

  return (
    <details className="py-3">
      <summary className="flex cursor-pointer items-center gap-3">
        <ServiceIcon kind={s.kind} />
        <span className="flex-1 font-semibold">{s.label}</span>
        <span className="tag">
          {s.ready ? "✓ configuré" : s.client_id ? "secret à ressaisir" : "pas configuré"}
        </span>
      </summary>
      <form onSubmit={submit} className="mt-4 grid grid-cols-[minmax(0,1fr)] gap-3 text-sm">
        <p>
          Adresse de retour à donner à {s.label}, telle quelle. Chaque site a la sienne (production, test) :
          tu peux mettre les deux dans la même application.
        </p>
        <CopyLine text={s.callback_url} label={`Adresse de retour pour ${s.label}`} />
        <details className="text-zinc-500">
          <summary className="cursor-pointer">Les étapes chez {s.label}</summary>
          <ol className="mt-2 grid list-decimal gap-1.5 pl-5">
            <li>
              Ouvre{" "}
              <a
                href={s.console_url}
                target="_blank"
                rel="noreferrer"
                className="font-semibold text-indigo-600 hover:underline dark:text-indigo-300"
              >
                la console de {s.label} ↗
              </a>
              .
            </li>
            {SETUP_STEPS[s.kind].map((step) => (
              <li key={step}>{step}</li>
            ))}
          </ol>
        </details>
        <label className="grid gap-1">
          Identifiant client
          <input
            required
            value={clientId}
            autoComplete="off"
            autoCapitalize="none"
            spellCheck={false}
            onChange={(e) => {
              setClientId(e.target.value);
              setSaved(false);
            }}
            className="input"
          />
        </label>
        <label className="grid gap-1">
          Secret
          <input
            type="password"
            required={!s.ready}
            value={secret}
            autoComplete="new-password"
            placeholder={s.ready ? "Enregistré, laisse vide pour le garder" : ""}
            onChange={(e) => {
              setSecret(e.target.value);
              setSaved(false);
            }}
            className="input"
          />
        </label>
        {error && <ErrorBox message={error} />}
        {saved && <p role="status">Enregistré. Le bouton {s.label} est sur la page de connexion.</p>}
        <div className="flex flex-wrap gap-2">
          <button type="submit" className="btn btn-sm" disabled={busy}>
            {busy ? "…" : "Enregistrer"}
          </button>
          {s.client_id && (
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              disabled={busy}
              onClick={() => void remove()}
            >
              Retirer
            </button>
          )}
        </div>
      </form>
    </details>
  );
}
