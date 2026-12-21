"use client";

import { useSearchParams } from "next/navigation";
import { useCallback, useState } from "react";
import { api, type AppSettings } from "@/lib/api";
import { draftFrom } from "@/lib/aiRoles";
import { fallbacksDraft } from "@/lib/fallbacks";
import { useResource } from "@/lib/useResource";
import { ApiStatus } from "./ApiStatus";
import { useAuth } from "./AuthProvider";
import { ConnectionsSection } from "./ConnectionsSection";
import { LearnerSettingsSection } from "./LearnerSettingsForm";
import { WorkshopSettingsSection } from "./WorkshopSettingsSection";
import { ErrorBox } from "./ErrorBox";
import { AssistantAISettings } from "./AssistantAISettings";
import { FallbacksForm } from "./FallbacksForm";
import { RolesForm } from "./RolesForm";

export function SettingsView() {
  const {
    data: settings,
    error: loadError,
    reload: load,
    setData: setSettings,
  } = useResource(useCallback(() => api.getSettings(), []));
  const [saveError, setError] = useState<string | null>(null);
  const error = loadError ?? saveError;
  const { user } = useAuth();
  const welcome = useSearchParams().get("welcome") === "1";

  /** Lance une action ; renvoie false si elle a échoué (message affiché en haut). */
  const run = async (action: () => Promise<AppSettings>) => {
    setError(null);
    try {
      setSettings(await action());
      return true;
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      return false;
    }
  };

  return (
    <>
      <h1 className="text-3xl font-bold tracking-tight">Réglages</h1>

      {welcome && (
        <p className="rounded-lg border border-indigo-200 bg-indigo-50 p-4 text-sm dark:border-indigo-900 dark:bg-indigo-950">
          👋 Compte créé ! Pour que l&apos;IA écrive tes cours, configure ci-dessous au moins un fournisseur
          d&apos;IA (clé API, Ollama sur ton ordinateur…). Tes clés sont chiffrées sur le serveur et ne
          servent qu&apos;à ton compte.
        </p>
      )}
      {error && <ErrorBox message={error} onRetry={load} />}

      {settings && (
        <section className="sheet" id="ia">
          <h2 className="sheet-title">Tes IA</h2>
          <p className="text-sm text-zinc-500">
            Une IA par rôle : celle qui écrit tes cours, une moins chère pour les parties simples, une qui
            relit. Choisis la connexion et, si tu veux, un autre modèle de la même connexion.
          </p>
          {settings.connections.length === 0 ? (
            <p className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-300">
              Aucune connexion pour l&apos;instant : ajoute-en une juste en dessous, puis choisis tes IA ici.
            </p>
          ) : (
            <RolesForm
              key={JSON.stringify(draftFrom(settings))}
              settings={settings}
              onSave={(roles) => run(() => api.updateRoles(roles))}
            />
          )}
        </section>
      )}

      {settings && (
        <section className="sheet" id="connexions">
          <h2 className="sheet-title">Tes connexions</h2>
          <p className="text-sm text-zinc-500">
            Une connexion = une clé (ou une adresse) chez un fournisseur. Tu peux en avoir plusieurs chez le
            même fournisseur, et utiliser plusieurs modèles avec la même clé.
          </p>
          {!settings.can_store_keys && (
            <p className="text-sm text-amber-600">
              Le serveur n&apos;a pas de SECRET_KEY : impossible d&apos;enregistrer une clé pour
              l&apos;instant.
            </p>
          )}
          <ConnectionsSection settings={settings} run={run} />
        </section>
      )}

      {settings && settings.connections.length > 0 && (
        <section className="sheet">
          <h2 className="sheet-title">Tes IA de secours</h2>
          <FallbacksForm
            key={JSON.stringify(fallbacksDraft(settings))}
            settings={settings}
            onSave={(value) => run(() => api.updateFallbacks(value))}
          />
        </section>
      )}

      {settings && <AssistantAISettings settings={settings} onSave={(v) => run(() => api.updateUses(v))} />}

      <LearnerSettingsSection />

      <WorkshopSettingsSection />

      {user?.is_admin && (
        <section className="sheet">
          <h2 className="sheet-title">État du système</h2>
          <ApiStatus />
        </section>
      )}
    </>
  );
}
