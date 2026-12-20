"use client";

import { useCallback, useState } from "react";
import { api } from "@/lib/api";
import { useResource } from "@/lib/useResource";

/** Réglage de l'atelier : lancer les préparations approfondies sans demander (désactivé par défaut). */
export function WorkshopSettingsSection() {
  const { data, error } = useResource(useCallback(() => api.getWorkshopSettings(), []));
  return (
    <section className="sheet">
      <h2 className="sheet-title">Atelier des exercices</h2>
      <p className="text-sm text-zinc-500">
        Certains exercices (une vraie photo à analyser, par exemple) gagnent à être préparés plus en
        profondeur : l&apos;IA examine l&apos;image avec des outils fixes (métadonnées, zoom, contraste) dans
        un espace isolé, puis réécrit le corrigé. C&apos;est plus long et plus cher, donc l&apos;app te montre
        la durée et le coût estimés et attend ton accord.
      </p>
      {error && <p className="text-sm text-red-600">{error}</p>}
      {data && <Toggle key={String(data.auto)} initial={data.auto} />}
    </section>
  );
}

function Toggle({ initial }: { initial: boolean }) {
  const [auto, setAuto] = useState(initial);
  const [message, setMessage] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const change = (value: boolean) => {
    setAuto(value);
    setSaving(true);
    setMessage(null);
    api.saveWorkshopSettings(value).then(
      (saved) => {
        setSaving(false);
        setAuto(saved.auto);
        setMessage("Enregistré ✓");
      },
      (err: unknown) => {
        setSaving(false);
        setAuto(!value);
        setMessage(err instanceof Error ? err.message : String(err));
      },
    );
  };

  return (
    <div className="mt-3 space-y-1">
      <label className="flex items-start gap-2 text-sm">
        <input
          type="checkbox"
          className="mt-1"
          checked={auto}
          disabled={saving}
          onChange={(e) => change(e.target.checked)}
        />
        <span>
          Lancer ces préparations sans me demander
          <span className="block text-xs text-zinc-500">
            Désactivé par défaut. Activé, chaque préparation proposée démarre seule après l&apos;écriture de
            la leçon, et son coût apparaît dans la page Coûts.
          </span>
        </span>
      </label>
      {message && <p className="text-sm">{message}</p>}
    </div>
  );
}
