"use client";

import { useCallback, useState } from "react";
import { api } from "@/lib/api";
import { type AIAppId, appOf } from "@/lib/claudeApp";
import { useResource } from "@/lib/useResource";
import { ConnectSteps } from "./ClaudeSteps";
import { ErrorBox } from "./ErrorBox";

const DATE = new Intl.DateTimeFormat("fr-FR", { dateStyle: "long" });

/** Réglages : les apps d'IA connectées à ce compte (CLA-01). */
export function ClaudeSettingsSection() {
  const {
    data: connector,
    error: loadError,
    reload,
    setData,
  } = useResource(useCallback(() => api.claudeConnector(), []));
  const [error, setError] = useState<string | null>(null);
  const [chosen, setChosen] = useState<AIAppId | null>(null);
  const cut = async () => {
    if (
      !window.confirm("Couper l'accès de toutes tes apps à ton compte Cursus ? Tu pourras les reconnecter.")
    )
      return;
    setError(null);
    try {
      setData(await api.disconnectClaude());
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };
  const steps = connector && (
    <ConnectSteps
      url={connector.url}
      app={chosen ?? appOf(connector.connections[0]?.client)}
      onChoose={setChosen}
    />
  );
  return (
    <section className="sheet" id="claude">
      <h2 className="sheet-title">Ton app d&apos;IA</h2>
      <p className="text-sm text-zinc-500">
        Écris tes cours avec ton abonnement Claude, Codex, Gemini ou Mistral, sans clé d&apos;IA : choisis «
        Ton app d&apos;IA » en créant un cours, puis parle-lui dans l&apos;app. Cursus ne reçoit aucun accès à
        ton compte chez eux.
      </p>
      {loadError && <ErrorBox message={loadError} onRetry={reload} />}
      {error && <ErrorBox message={error} />}
      {connector && connector.connections.length > 0 && (
        <div className="grid gap-3 text-sm">
          <ul className="grid gap-1">
            {connector.connections.map((c, i) => (
              <li key={`${i}-${c.created_at}`}>
                <strong>{c.client}</strong>, depuis le {DATE.format(new Date(c.created_at))}
                <span className="text-zinc-500"> · utilisée le {DATE.format(new Date(c.last_used_at))}</span>
              </li>
            ))}
          </ul>
          <button type="button" className="btn btn-ghost btn-sm w-fit" onClick={() => void cut()}>
            Couper l&apos;accès
          </button>
        </div>
      )}
      {connector && connector.connections.length === 0 && steps}
      {connector && connector.connections.length > 0 && (
        <details className="text-sm">
          <summary className="cursor-pointer text-zinc-500">Connecter une autre app</summary>
          <div className="mt-3">{steps}</div>
        </details>
      )}
    </section>
  );
}
