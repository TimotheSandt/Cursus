"use client";

import { useCallback, useState } from "react";
import { useRouter } from "next/navigation";
import { api, type AuthorInvitation } from "@/lib/api";
import { parseOptionalLimit } from "@/lib/coauthors";
import { countUnits, isChapters } from "@/lib/courseFormat";
import { useResource } from "@/lib/useResource";
import { AuthorLimit } from "./AuthorLimit";
import { ErrorBox } from "./ErrorBox";

function InvitationCard({
  invitation: i,
  onDeclined,
}: {
  invitation: AuthorInvitation;
  onDeclined: () => void;
}) {
  const router = useRouter();
  const [lends, setLends] = useState(true);
  const [limit, setLimit] = useState("2");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const value = parseOptionalLimit(limit);
  const chapters = isChapters(i.format);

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
    <article className="card pop grid gap-3" aria-label={`Invitation : ${i.title}`}>
      <div className="grid gap-1">
        <h3 className="text-lg font-bold">
          ✍️ {i.creator} t&apos;invite à écrire un {chapters ? "cours" : "parcours"}
        </h3>
        <p>
          « {i.title} »{i.levels > 0 && ` · ${countUnits(i.format, i.levels)}`}
        </p>
        {i.description && <p className="text-sm text-zinc-500">{i.description}</p>}
      </div>
      <label className="flex items-start gap-2 text-sm">
        <input
          type="checkbox"
          className="mt-1"
          checked={lends}
          disabled={busy}
          onChange={(e) => setLends(e.target.checked)}
        />
        <span>
          <b>Mon IA {chapters ? "mène sa part des séances" : "écrit sa part des leçons"}</b>
          <span className="block text-zinc-500">
            {lends
              ? `Même quand c'est ${i.creator} qui lance (sauf un abonnement Claude, qui ne sert que ce que tu lances). Ta clé n'est jamais montrée.`
              : "Tu es auteur quand même : l'IA des autres écrit, dans leur limite."}
          </span>
        </span>
      </label>
      {lends && (
        <AuthorLimit id={`limite-${i.course_id}`} value={limit} onChange={setLimit} disabled={busy} />
      )}
      {error && <ErrorBox message={error} />}
      <div className="flex flex-wrap gap-3">
        <button
          type="button"
          className="btn btn-rust btn-sm"
          disabled={busy || (lends && value === undefined)}
          onClick={() =>
            void run(async () => {
              await api.acceptAuthorInvitation(i.course_id, lends, lends ? (value ?? null) : null);
              router.push(`/courses/${i.course_id}`);
            })
          }
        >
          Accepter
        </button>
        <button
          type="button"
          className="btn btn-ghost btn-sm"
          disabled={busy}
          onClick={() =>
            void run(async () => {
              await api.declineAuthorInvitation(i.course_id);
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

/** Cours qu'un ami propose d'écrire à plusieurs, sur l'accueil (rien s'il n'y en a pas). */
export function AuthorInvitations() {
  const { data, reload } = useResource(useCallback(() => api.getAuthorInvitations(), []));
  if (!data?.length) return null;
  return (
    <section className="grid gap-3" aria-label="Invitations à écrire un cours">
      {data.map((i) => (
        <InvitationCard key={i.course_id} invitation={i} onDeclined={reload} />
      ))}
    </section>
  );
}
