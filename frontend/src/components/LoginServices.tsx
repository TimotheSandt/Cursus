"use client";

import { useSearchParams } from "next/navigation";
import { useCallback, useState } from "react";
import { api } from "@/lib/api";
import { type LoginService, serviceFailure, type ServiceKind } from "@/lib/loginServices";
import { useResource } from "@/lib/useResource";
import { ErrorBox } from "./ErrorBox";
import { ServiceIcon } from "./ServiceIcon";

const message = (e: unknown) => (e instanceof Error ? e.message : String(e));

/** Boutons « Continuer avec Google » de la page de connexion ; rien si aucun n'est configuré. */
export function LoginServiceButtons({ services, next }: { services: LoginService[]; next: string }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (services.length === 0) return null;
  const leave = async (kind: ServiceKind) => {
    setBusy(true);
    setError(null);
    try {
      window.location.assign((await api.startService(kind, next)).url);
    } catch (e) {
      setError(message(e));
      setBusy(false);
    }
  };
  return (
    <div className="grid gap-3">
      <div className="flex items-center gap-3 text-sm text-zinc-500" aria-hidden>
        <hr className="flex-1 border-zinc-200 dark:border-zinc-800" />
        ou
        <hr className="flex-1 border-zinc-200 dark:border-zinc-800" />
      </div>
      {services.map((s) => (
        <button
          key={s.kind}
          type="button"
          disabled={busy}
          onClick={() => void leave(s.kind)}
          className="btn btn-ghost w-full gap-3"
        >
          <ServiceIcon kind={s.kind} />
          Continuer avec {s.label}
        </button>
      ))}
      {error && (
        <p role="alert" className="text-sm text-red-600">
          {error}
        </p>
      )}
    </div>
  );
}

/** Réglages : services reliés au compte. La section n'existe pas si aucun n'est configuré. */
export function LinkedServicesSection() {
  const { data, error: loadError, reload } = useResource(useCallback(() => api.linkedServices(), []));
  const failure = serviceFailure(useSearchParams());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (loadError) return <ErrorBox message={loadError} onRetry={reload} />;
  if (!data?.length) return null;

  const run = async (action: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (e) {
      setError(message(e));
      setBusy(false);
    }
  };
  return (
    <section className="sheet" id="connexion">
      <h2 className="sheet-title">Se connecter avec un service</h2>
      <p className="text-sm text-zinc-500">
        Relie un service pour entrer sans mot de passe. Cursus n&apos;en garde que ton adresse e-mail et
        l&apos;identifiant de ton compte, sans accès au reste.
      </p>
      {(error ?? failure) && <ErrorBox message={error ?? failure ?? ""} />}
      <ul className="divide-y divide-zinc-200 dark:divide-zinc-800">
        {data.map((s) => (
          <li key={s.kind} className="flex flex-wrap items-center gap-3 py-3">
            <ServiceIcon kind={s.kind} />
            <span className="grid min-w-0 flex-1">
              <span className="font-semibold">{s.label}</span>
              <span className="text-sm break-words text-zinc-500">
                {s.email ?? "Pas relié"}
                {!s.available && " · ne marche plus ici, l'administrateur l'a retiré"}
                {s.email && !s.can_detach && " · ton seul moyen de te connecter"}
              </span>
            </span>
            {s.email === null ? (
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                disabled={busy}
                onClick={() =>
                  void run(async () =>
                    window.location.assign((await api.startService(s.kind, "/settings", true)).url),
                  )
                }
              >
                Relier
              </button>
            ) : (
              s.can_detach && (
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  disabled={busy}
                  onClick={() =>
                    void run(async () => {
                      await api.unlinkService(s.kind);
                      setBusy(false);
                      reload();
                    })
                  }
                >
                  Retirer
                </button>
              )
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
