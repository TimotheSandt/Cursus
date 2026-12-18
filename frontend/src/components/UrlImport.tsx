"use client";

import { useState } from "react";
import { api, type DocumentInfo } from "@/lib/api";
import { buttonClass } from "./blocks/Feedback";
import { ErrorBox } from "./ErrorBox";

/**
 * Champ « adresse d'une page web » : le serveur lit la page et l'enregistre comme document.
 * Pas de <form> : le composant peut se trouver dans le formulaire de création d'un cours.
 */
export function UrlImport({
  onImported,
  disabled = false,
}: {
  onImported: (doc: DocumentInfo) => void;
  disabled?: boolean;
}) {
  const [url, setUrl] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async () => {
    if (!url.trim() || busy) return;
    setBusy(true);
    setError(null);
    try {
      const doc = await api.importUrl(url.trim());
      setUrl("");
      onImported(doc);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
    setBusy(false);
  };

  return (
    <div className="grid gap-2">
      <div className="flex flex-wrap gap-2">
        <input
          type="url"
          inputMode="url"
          aria-label="Adresse d'une page web"
          placeholder="https://fr.wikipedia.org/wiki/Photosynthèse"
          value={url}
          disabled={disabled || busy}
          onChange={(e) => setUrl(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault(); // ne pas envoyer le formulaire qui contient le champ
              submit();
            }
          }}
          className="min-w-0 flex-1 rounded-lg border-2 border-zinc-300 bg-transparent px-3 py-2 dark:border-zinc-700"
        />
        <button
          type="button"
          onClick={submit}
          disabled={disabled || busy || !url.trim()}
          className={buttonClass}
        >
          {busy ? "Lecture de la page…" : "Ajouter la page"}
        </button>
      </div>
      {error && <ErrorBox message={error} />}
    </div>
  );
}
