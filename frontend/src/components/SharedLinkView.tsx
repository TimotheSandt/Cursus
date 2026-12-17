"use client";

import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { ErrorBox } from "./ErrorBox";

/** Lien de partage : le cours rejoint « Mes cours » du compte connecté, puis on l'ouvre. */
export function SharedLinkView() {
  const { token } = useParams<{ token: string }>();
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    api.openShared(token).then(
      (course) => !cancelled && router.replace(`/courses/${course.id}`),
      (e: unknown) => !cancelled && setError(e instanceof Error ? e.message : String(e)),
    );
    return () => {
      cancelled = true;
    };
  }, [token, router]);

  return error ? <ErrorBox message={error} /> : <p className="text-zinc-500">Ouverture du cours partagé…</p>;
}
