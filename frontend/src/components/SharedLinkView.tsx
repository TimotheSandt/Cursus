"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, type Offer } from "@/lib/api";
import { ErrorBox } from "./ErrorBox";
import { OfferCard } from "./OfferCard";

/** Lien de partage : un parcours rejoint « Mes cours » du compte connecté, puis on l'ouvre ;
 * un cours est proposé : on l'accepte (sa propre copie) ou on le refuse. */
export function SharedLinkView() {
  const { token } = useParams<{ token: string }>();
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const [offer, setOffer] = useState<Offer | null>(null);
  const [declined, setDeclined] = useState(false);

  useEffect(() => {
    let cancelled = false;
    api.openShared(token).then(
      ({ course, offer }) => {
        if (cancelled) return;
        if (course) router.replace(`/courses/${course.id}`);
        else setOffer(offer);
      },
      (e: unknown) => !cancelled && setError(e instanceof Error ? e.message : String(e)),
    );
    return () => {
      cancelled = true;
    };
  }, [token, router]);

  if (error) return <ErrorBox message={error} />;
  if (declined)
    return (
      <p className="text-zinc-500">
        Partage refusé. <Link href="/">Retour à l&apos;accueil</Link>
      </p>
    );
  if (offer)
    return (
      <div className="mx-auto grid max-w-xl gap-4">
        <OfferCard
          offer={offer}
          onAccepted={(copy) => router.replace(`/courses/${copy.id}`)}
          onDeclined={() => setDeclined(true)}
        />
      </div>
    );
  return <p className="text-zinc-500">Ouverture du cours partagé…</p>;
}
