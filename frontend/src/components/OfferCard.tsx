"use client";

import { useCallback, useState } from "react";
import { api, type Course, type Offer } from "@/lib/api";
import { offerSummary } from "@/lib/offers";
import { useResource } from "@/lib/useResource";
import { ErrorBox } from "./ErrorBox";

/** Un cours partagé avec toi : l'accepter (ta propre copie, ou la mise à jour de ses documents)
 * ou le refuser. Chaque partage attend ta réponse. */
export function OfferCard({
  offer,
  onAccepted,
  onDeclined,
}: {
  offer: Offer;
  onAccepted: (course: Course) => void;
  onDeclined: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const update = offer.copy_id !== null;

  const run = async (action: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setBusy(false);
    }
  };

  return (
    <article className="card grid gap-2" aria-label={`Partage : ${offer.title}`}>
      <p className="eyebrow">
        {update ? "Mise à jour d'un cours partagé" : "Cours partagé avec toi"}
        {offer.author_email && <> · par {offer.author_email}</>}
      </p>
      <h3 className="text-lg font-bold">{offer.title}</h3>
      {!update && offer.description && <p className="text-sm text-zinc-500">{offer.description}</p>}
      <p className="text-sm">{offerSummary(offer)}</p>
      {update && offer.added.length > 0 && (
        <p className="text-sm text-emerald-700 dark:text-emerald-400">+ document {offer.added.join(", ")}</p>
      )}
      {update && offer.new_chapters.length > 0 && (
        <ul className="grid gap-0.5 text-sm text-indigo-700 dark:text-indigo-300">
          {offer.new_chapters.map((c) => (
            <li key={c}>+ chapitre {c}</li>
          ))}
        </ul>
      )}
      {update && offer.removed.length > 0 && (
        <p className="text-sm text-red-700 dark:text-red-400">− document {offer.removed.join(", ")}</p>
      )}
      {error && <ErrorBox message={error} />}
      <div className="flex flex-wrap gap-3">
        <button
          type="button"
          className="btn btn-sm"
          disabled={busy}
          onClick={() => run(async () => onAccepted(await api.acceptOffer(offer.id)))}
        >
          {update ? "Mettre à jour ma copie" : "Accepter et avoir ma copie"}
        </button>
        <button
          type="button"
          className="btn btn-ghost btn-sm"
          disabled={busy}
          onClick={() =>
            run(async () => {
              await api.declineOffer(offer.id);
              onDeclined();
            })
          }
        >
          Refuser
        </button>
      </div>
    </article>
  );
}

/** Partages en attente de ta réponse, en haut de l'accueil (rien s'il n'y en a pas). */
export function PendingOffers({ onAccepted }: { onAccepted: () => void }) {
  const { data: offers, reload } = useResource(useCallback(() => api.listOffers(), []));
  if (!offers || offers.length === 0) return null;
  return (
    <section className="grid gap-3" aria-labelledby="partages">
      <h2 id="partages" className="text-xl font-bold">
        Partagé avec toi
      </h2>
      {offers.map((o) => (
        <OfferCard
          key={o.id}
          offer={o}
          onAccepted={() => {
            reload();
            onAccepted();
          }}
          onDeclined={reload}
        />
      ))}
    </section>
  );
}
