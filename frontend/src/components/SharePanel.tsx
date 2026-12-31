"use client";

import { useCallback, useState } from "react";
import { api, type Course, type Reader, type Sharing, shareUrl } from "@/lib/api";
import { isChapters } from "@/lib/courseFormat";
import { publishBlocker } from "@/lib/publish";
import { useResource } from "@/lib/useResource";
import { useAuth } from "./AuthProvider";
import { buttonClass } from "./blocks/Feedback";
import { ErrorBox } from "./ErrorBox";

const VIA_LABELS = { account: "ajouté par toi", link: "par le lien", public: "depuis le catalogue" };
const STATE_LABELS = { pending: "attend sa réponse", accepted: "a sa copie", declined: "a refusé" };

function readerNote(r: Reader): string {
  return r.state ? `${VIA_LABELS[r.via]} · ${STATE_LABELS[r.state]}` : VIA_LABELS[r.via];
}

/** Partage d'un cours par son auteur : lien, comptes, publication dans le catalogue (parcours).
 * Un cours ne se publie pas : il se partage par copie, que le receveur accepte ; « Repartager »
 * lui envoie les documents ajoutés ou retirés depuis. */
export function SharePanel({ course, onChange }: { course: Course; onChange: (c: Course) => void }) {
  const {
    data: sharing,
    error: loadError,
    reload,
    setData,
  } = useResource(useCallback(() => api.getSharing(course.id), [course.id]));
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [reshared, setReshared] = useState<number | null>(null);
  const byCopy = isChapters(course.format);

  const run = async (action: () => Promise<Sharing | void>) => {
    setBusy(true);
    setError(null);
    try {
      const result = await action();
      if (result) setData(result);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const link = sharing?.link_token ? shareUrl(sharing.link_token, window.location.origin) : null;
  const forbidden = useAuth().user?.sharing_blocked
    ? "L'administrateur a bloqué le partage pour ton compte."
    : course.removed_reason
      ? "L'administrateur a retiré ce cours du partage."
      : null;
  const blocker = forbidden ?? publishBlocker(course);

  return (
    <details className="rounded-xl border border-zinc-200 p-4 dark:border-zinc-800">
      <summary className="cursor-pointer font-semibold">
        Partager {course.visibility === "public" && <span className="font-normal">· 🌍 public</span>}
      </summary>
      <div className="mt-3 grid gap-5 text-sm">
        {loadError && <ErrorBox message={loadError} onRetry={reload} />}
        {error && <ErrorBox message={error} />}
        {forbidden && <p className="text-amber-700 dark:text-amber-400">{forbidden}</p>}
        <p className="text-zinc-500" data-testid="share-exercises-note">
          📝 Les exercices du cours sont partagés avec lui (énoncé et fichiers du sujet), sans ta discussion
          avec l&apos;assistant, ton travail ni ton avancement. Pour les montrer, partage l&apos;exercice
          lui-même depuis sa page.
        </p>

        <section className="grid gap-2">
          <h3 className="font-medium">Lien de partage</h3>
          <p className="text-zinc-500">
            {byCopy
              ? "Toute personne qui a le lien et un compte peut accepter le cours : elle en a sa propre copie, qu'elle complète avec ses documents."
              : "Toute personne qui a le lien et un compte peut suivre le cours, avec sa propre progression."}
          </p>
          {link ? (
            <>
              <input
                readOnly
                aria-label="Lien de partage"
                value={link}
                onFocus={(e) => e.target.select()}
                className="input"
              />
              <div className="flex flex-wrap gap-3">
                <button
                  type="button"
                  className={buttonClass}
                  onClick={async () => {
                    await navigator.clipboard?.writeText(link);
                    setCopied(true);
                  }}
                >
                  {copied ? "Copié ✓" : "Copier le lien"}
                </button>
                <button
                  type="button"
                  disabled={busy}
                  className="text-indigo-600 hover:underline"
                  onClick={() => run(() => api.enableLink(course.id))}
                >
                  Nouveau lien
                </button>
                <button
                  type="button"
                  disabled={busy}
                  className="text-red-600 hover:underline"
                  onClick={() => run(() => api.disableLink(course.id))}
                >
                  Désactiver
                </button>
              </div>
            </>
          ) : (
            <button
              type="button"
              disabled={busy || forbidden !== null}
              className={`${buttonClass} w-fit`}
              onClick={() => run(() => api.enableLink(course.id))}
            >
              Créer un lien
            </button>
          )}
        </section>

        <section className="grid gap-2">
          <h3 className="font-medium">Avec un compte</h3>
          <form
            className="flex flex-wrap gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              run(async () => {
                const result = await api.shareWithAccount(course.id, email);
                setEmail("");
                return result;
              });
            }}
          >
            <input
              type="email"
              required
              aria-label="E-mail du compte"
              placeholder="e-mail de son compte Cursus"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="flex-1 input"
            />
            <button type="submit" className={buttonClass} disabled={busy || forbidden !== null}>
              Partager
            </button>
          </form>
          {sharing && sharing.readers.length > 0 && (
            <ul className="grid gap-1">
              {sharing.readers.map((r) => (
                <li key={r.id} className="flex items-start gap-3">
                  <span className="grid min-w-0">
                    <span className="truncate">{r.email ?? "Un compte"}</span>
                    <span className="text-zinc-500">{readerNote(r)}</span>
                  </span>
                  <button
                    type="button"
                    disabled={busy}
                    className="ml-auto shrink-0 text-red-600 hover:underline"
                    onClick={() => run(() => api.removeReader(course.id, r.id))}
                  >
                    {r.state ? "Ne plus lui partager" : "Retirer"}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        {byCopy && (
          <section className="grid gap-2">
            <h3 className="font-medium">Repartager</h3>
            <p className="text-zinc-500">
              Tu as changé des documents ou ajouté des chapitres ? Repartage : chaque personne qui a ta copie
              doit accepter, puis reçoit seulement les documents et chapitres ajoutés et perd les documents
              retirés. Ses propres changements restent.
            </p>
            <button
              type="button"
              disabled={busy || forbidden !== null || !sharing?.readers.some((r) => r.state === "accepted")}
              className={`${buttonClass} w-fit`}
              onClick={() =>
                run(async () => {
                  setReshared((await api.reshare(course.id)).receivers);
                  return api.getSharing(course.id);
                })
              }
            >
              Repartager
            </button>
            {reshared !== null && (
              <p role="status">
                Partage envoyé à {reshared} personne{reshared > 1 ? "s" : ""} : à elles d&apos;accepter.
              </p>
            )}
          </section>
        )}

        {!byCopy && (
          <section className="grid gap-2">
            <h3 className="font-medium">Catalogue public</h3>
            {course.visibility === "public" ? (
              <>
                <p>🌍 Ce cours est dans le catalogue : tout le monde peut le trouver et le suivre.</p>
                <button
                  type="button"
                  disabled={busy}
                  className="w-fit text-red-600 hover:underline"
                  onClick={() =>
                    run(async () => {
                      onChange(await api.unpublish(course.id));
                      reload();
                    })
                  }
                >
                  Retirer du catalogue
                </button>
              </>
            ) : (
              <>
                <p className="text-zinc-500">
                  Seul un cours généré en entier, que tu as fait toi-même jusqu&apos;au bout, sur un sujet
                  général, peut être public. Les sujets sur une personne ou avec des informations personnelles
                  sont refusés ; l&apos;IA vérifie avant de publier. Un cours publié ne peut plus être
                  régénéré.
                </p>
                {blocker && !forbidden && <p className="text-amber-700 dark:text-amber-400">{blocker}</p>}
                <button
                  type="button"
                  disabled={busy || blocker !== null}
                  className={`${buttonClass} w-fit`}
                  title={blocker ?? undefined}
                  onClick={() => run(async () => onChange(await api.publish(course.id)))}
                >
                  {busy ? "Vérification…" : "Publier dans le catalogue"}
                </button>
              </>
            )}
          </section>
        )}
      </div>
    </details>
  );
}
