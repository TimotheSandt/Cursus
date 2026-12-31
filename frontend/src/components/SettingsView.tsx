"use client";

import { useSearchParams } from "next/navigation";
import { useCallback, useState } from "react";
import { api, type AppSettings } from "@/lib/api";
import { useResource } from "@/lib/useResource";
import { ApiStatus } from "./ApiStatus";
import { useAuth } from "./AuthProvider";
import { CloudSettingsSection } from "./CloudSettingsSection";
import { ClaudeSettingsSection } from "./ClaudeSettingsSection";
import { ConnectionsSection } from "./ConnectionsSection";
import { LearnerSettingsSection } from "./LearnerSettingsForm";
import { WorkshopSettingsSection } from "./WorkshopSettingsSection";
import { ErrorBox } from "./ErrorBox";
import { AIList } from "./AIList";
import { AISharesSection } from "./AIShares";
import { LinkedServicesSection } from "./LoginServices";
import { PasswordForm } from "./PasswordForm";
import { RolesForm } from "./RolesForm";
import { UsernameForm } from "./UsernameForm";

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
          d&apos;IA (clé API, Ollama sur ton ordinateur…). Tu as déjà Claude, Codex ou Gemini ? Connecte ton
          app plus bas : pas besoin de clé. Tes clés sont chiffrées sur le serveur et ne servent qu&apos;à ton
          compte, sauf si tu en partages une.
        </p>
      )}
      {error && <ErrorBox message={error} onRetry={load} />}

      <section className="sheet" id="pseudo">
        <h2 className="sheet-title">Ton pseudo</h2>
        <p className="text-sm text-zinc-500">
          Le nom que les autres voient dans les salons de quiz, et qu&apos;ils cherchent pour t&apos;inviter.
        </p>
        <UsernameForm />
      </section>

      {settings && (
        <section className="sheet" id="ia">
          <h2 className="sheet-title">Tes IA</h2>
          <p className="text-sm text-zinc-500">
            Range tes IA de la plus forte à la plus faible en les faisant glisser. Coche sur chacune ce
            qu&apos;elle fait ; si tu changes son modèle, elle garde ses rôles. Une nouvelle connexion arrive
            toute seule en bas de la liste. Tout s&apos;enregistre tout seul.
          </p>
          {settings.connections.length === 0 ? (
            <p className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-300">
              Aucune connexion pour l&apos;instant : ajoute-en une juste en dessous, elle apparaîtra ici.
            </p>
          ) : (
            <>
              <AIList settings={settings} onSave={(value) => run(() => api.updateFallbacks(value))} />
              <RolesForm settings={settings} onSave={(value) => run(() => api.updateAIOptions(value))} />
            </>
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

      <ClaudeSettingsSection />

      {settings && (
        <section className="sheet" id="partage">
          <h2 className="sheet-title">Partager une IA</h2>
          <AISharesSection settings={settings} onChange={load} />
        </section>
      )}

      <LearnerSettingsSection />

      {user?.is_admin && <CloudSettingsSection />}

      <WorkshopSettingsSection />

      {user?.is_admin && (
        <section className="sheet">
          <h2 className="sheet-title">État du système</h2>
          <ApiStatus />
        </section>
      )}

      <LinkedServicesSection />

      <section className="sheet" id="mot-de-passe">
        <h2 className="sheet-title">Ton mot de passe</h2>
        <p className="text-sm text-zinc-500">
          {user?.has_password === false
            ? "Tu n'en as pas : tu te connectes avec un service. En choisir un te donne un autre moyen d'entrer, et déconnecte tes autres appareils et tes apps d'IA."
            : "Le changer déconnecte tes autres appareils et tes apps d'IA."}
        </p>
        <PasswordForm />
      </section>
    </>
  );
}
