"use client";

import { useRouter } from "next/navigation";
import { useCallback, useState } from "react";
import { api, type Authors, type Course, type CourseAuthor } from "@/lib/api";
import {
  aheadLabel,
  authorLine,
  authorTag,
  byline,
  nextLine,
  parseOptionalLimit,
  selfOnly,
} from "@/lib/coauthors";
import { isChapters } from "@/lib/courseFormat";
import { allLessons } from "@/lib/levels";
import { limitText } from "@/lib/shares";
import { useResource } from "@/lib/useResource";
import { AuthorLimit } from "./AuthorLimit";
import { ErrorBox } from "./ErrorBox";
import { UsernameSearch } from "./UsernameSearch";

const AHEAD = 3;
const SHOWN_TURNS = 20;
// Une couleur par auteur, dans l'ordre où ils ont rejoint le cours.
const COLORS = [
  "bg-indigo-600",
  "bg-teal-700",
  "bg-red-600",
  "bg-emerald-700",
  "bg-amber-700",
  "bg-zinc-600",
];

function Avatar({ author, color, small }: { author: CourseAuthor; color: string; small?: boolean }) {
  return (
    <span
      aria-hidden
      className={`grid shrink-0 place-items-center rounded-full font-bold text-white ${color} ${
        small ? "size-6 text-xs" : "size-9"
      }`}
    >
      {author.username[0]?.toUpperCase()}
    </span>
  );
}

/** Auteurs du cours (COA-*) : qui a écrit quoi, à qui le tour, inviter, régler son IA. */
export function AuthorsCard({ course, onChange }: { course: Course; onChange: (c: Course) => void }) {
  const router = useRouter();
  // Relu quand une leçon vient d'être écrite : le tour a changé.
  const written = `${course.lessons_generated}/${allLessons(course).some((l) => l.generating)}`;
  const {
    data,
    error: loadError,
    reload,
    setData,
  } = useResource(
    useCallback(() => {
      void written;
      return api.getAuthors(course.id);
    }, [course.id, written]),
  );
  const [panel, setPanel] = useState<"invite" | "lend" | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!data) return loadError ? <ErrorBox message={loadError} onRetry={reload} /> : null;

  const run = async (action: () => Promise<Authors | void>) => {
    setBusy(true);
    setError(null);
    try {
      const next = await action();
      if (next) setData(next);
      return true;
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      return false;
    } finally {
      setBusy(false);
    }
  };

  const creator = course.role === "owner";
  const chapters = isChapters(course.format);
  const what = chapters ? "cours" : "parcours";
  const me = data.authors.find((a) => a.id === data.me);
  const together = data.authors.length > 1;
  const shared = byline(data) !== null;
  const colorOf = (id: number) =>
    COLORS[
      Math.max(
        0,
        data.authors.findIndex((a) => a.id === id),
      ) % COLORS.length
    ];
  const byId = new Map(data.authors.map((a) => [a.id, a]));
  const shownTurns = data.turns.slice(-SHOWN_TURNS).flatMap((id) => byId.get(id) ?? []);
  const next = data.next_author_id === null ? undefined : byId.get(data.next_author_id);
  const ahead = Math.min(AHEAD, data.ahead);
  const writing = allLessons(course).some((l) => l.generating) || course.generating;

  const remove = async (author: CourseAuthor) => {
    const self = author.id === data.me;
    const question = self
      ? `Ne plus être auteur de « ${course.title} » ? Tu gardes la lecture et ta progression, et ton IA n'écrit plus.`
      : author.accepted
        ? `Retirer ${author.username} des auteurs ? Son IA n'écrira plus ; la lecture et la progression restent.`
        : `Annuler l'invitation de ${author.username} ?`;
    if (!window.confirm(question)) return;
    await run(async () => {
      await api.removeAuthor(course.id, author.id);
      if (self) {
        onChange(await api.getCourse(course.id));
        router.refresh();
      } else return api.getAuthors(course.id);
    });
  };

  return (
    <section className="card grid gap-3 text-sm" aria-labelledby="auteurs">
      <h2 id="auteurs" className="font-sans text-base font-bold">
        {together ? "✍️ Auteurs" : "✍️ Écrire à plusieurs"}
      </h2>
      {error && <ErrorBox message={error} />}
      {!together && (
        <p className="text-zinc-500">
          Invite un pote : vos IA {chapters ? "mènent les séances" : "écrivent les leçons"} chacune leur tour,
          même quand une seule personne {chapters ? "révise" : "avance"}.
        </p>
      )}
      {together && (
        <ul className="grid gap-3">
          {data.authors.map((a) => {
            const tag = shared ? authorTag(a, data) : null;
            return (
              <li key={a.id} className="flex items-center gap-3">
                <Avatar author={a} color={colorOf(a.id)} />
                <span className="grid min-w-0 flex-1">
                  <b className="truncate">{a.id === data.me ? "Toi" : a.username}</b>
                  <span className="text-zinc-500">{authorLine(a, data.turns, course.format)}</span>
                  {a.id !== data.me && creator && (
                    <button
                      type="button"
                      className="w-fit text-zinc-500 underline"
                      disabled={busy}
                      onClick={() => void remove(a)}
                    >
                      {a.accepted ? "Retirer" : "Annuler l'invitation"}
                    </button>
                  )}
                </span>
                {tag && (
                  <span className={`tag shrink-0 ${tag.warn ? "tag-rust" : "tag-teal"}`}>{tag.label}</span>
                )}
              </li>
            );
          })}
        </ul>
      )}
      {shared && (
        <>
          {shownTurns.length > 0 && (
            <p
              className="flex flex-wrap items-center gap-1"
              role="img"
              aria-label={`Derniers tours : ${shownTurns.map((a) => (a.id === data.me ? "toi" : a.username)).join(", ")}`}
            >
              {shownTurns.map((a, i) => (
                <Avatar key={i} author={a} color={colorOf(a.id)} small />
              ))}
              {next && (
                <span className="grid size-6 place-items-center rounded-full border-2 border-dashed border-zinc-400 text-xs font-bold text-zinc-500">
                  {next.username[0]?.toUpperCase()}
                </span>
              )}
            </p>
          )}
          <p className="text-zinc-600 dark:text-zinc-400" data-testid="next-author">
            {nextLine(data, course.format)}
          </p>
          {selfOnly(data).map((a) => (
            <p key={a.id} className="text-zinc-500">
              L&apos;IA de {a.username} est un abonnement : elle n&apos;écrit que ce que {a.username} lance.
            </p>
          ))}
          {!chapters && me?.lends && (
            <div className="grid gap-2 border-t border-zinc-200 pt-3 dark:border-zinc-800">
              <button
                type="button"
                className="btn btn-rust btn-sm w-fit"
                disabled={busy || writing || ahead === 0}
                onClick={() =>
                  void run(async () => {
                    onChange(await api.writeAhead(course.id, ahead));
                  })
                }
              >
                {writing ? "Écriture en cours…" : me.limit_reached ? "Limite atteinte" : aheadLabel(ahead)}
              </button>
              <p className="text-zinc-500">
                Ton IA prend de l&apos;avance : ces leçons seront prêtes pour tout le monde, puis les autres
                IA rattrapent.
              </p>
            </div>
          )}
        </>
      )}
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-zinc-200 pt-3 dark:border-zinc-800">
        {creator && (
          <button
            type="button"
            className="btn btn-ghost btn-sm"
            aria-expanded={panel === "invite"}
            onClick={() => setPanel(panel === "invite" ? null : "invite")}
          >
            + Inviter
          </button>
        )}
        {together && (
          <button
            type="button"
            className="text-indigo-600 hover:underline dark:text-indigo-300"
            aria-expanded={panel === "lend"}
            onClick={() => setPanel(panel === "lend" ? null : "lend")}
          >
            Régler mon IA
          </button>
        )}
        {!creator && me && (
          <button type="button" className="text-red-600 hover:underline" onClick={() => void remove(me)}>
            Ne plus être auteur
          </button>
        )}
      </div>
      {panel === "invite" && (
        <InviteForm
          first={!together}
          busy={busy}
          onInvite={(name, limit) =>
            run(() => api.inviteAuthor(course.id, name, limit)).then((ok) => {
              if (ok) setPanel(null);
            })
          }
        />
      )}
      {panel === "lend" && me && (
        <LendForm
          me={me}
          busy={busy}
          onSave={(lends, limit) =>
            run(() => api.lendMyAI(course.id, lends, limit)).then((ok) => {
              if (ok) setPanel(null);
            })
          }
        />
      )}
      {together && (
        <details>
          <summary className="cursor-pointer text-zinc-500">Ce que chacun peut faire</summary>
          <p className="mt-2 text-zinc-600 dark:text-zinc-400">
            Tous les auteurs font écrire, ajoutent des documents et réorientent le {what}. Seul le créateur
            invite, retire un auteur, partage ou supprime. Chacun garde sa progression
            {chapters ? " et ne voit que ses séances" : ""}. La clé d&apos;IA de chacun n&apos;est jamais
            montrée.
          </p>
        </details>
      )}
    </section>
  );
}

function InviteForm({
  first,
  busy,
  onInvite,
}: {
  /** Première invitation : la limite de sa propre IA se choisit en même temps. */
  first: boolean;
  busy: boolean;
  onInvite: (name: string, limit: number | null) => void;
}) {
  const [name, setName] = useState("");
  const [limit, setLimit] = useState("");
  const value = parseOptionalLimit(limit);
  return (
    <form
      className="grid gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (name.trim() && value !== undefined) onInvite(name.trim(), value);
      }}
    >
      <UsernameSearch id="inviter-auteur" value={name} onChange={setName} onPick={setName} disabled={busy} />
      {first && (
        <>
          <AuthorLimit id="ma-limite" value={limit} onChange={setLimit} disabled={busy} />
          <p className="text-zinc-500">Cette limite est celle de ton IA. Ton pote choisira la sienne.</p>
        </>
      )}
      <button
        type="submit"
        className="btn btn-sm w-fit"
        disabled={busy || !name.trim() || value === undefined}
      >
        Envoyer l&apos;invitation
      </button>
    </form>
  );
}

function LendForm({
  me,
  busy,
  onSave,
}: {
  me: CourseAuthor;
  busy: boolean;
  onSave: (lends: boolean, limit: number | null) => void;
}) {
  const [lends, setLends] = useState(me.lends);
  const [limit, setLimit] = useState(me.limit_usd === null ? "" : limitText(me.limit_usd));
  const value = parseOptionalLimit(limit);
  return (
    <form
      className="grid gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (value !== undefined) onSave(lends, value);
      }}
    >
      <label className="flex items-start gap-2">
        <input
          type="checkbox"
          className="mt-1"
          checked={lends}
          disabled={busy}
          onChange={(e) => setLends(e.target.checked)}
        />
        <span>
          Mon IA écrit sa part
          <span className="block text-zinc-500">
            Même quand un autre auteur lance l&apos;écriture (sauf un abonnement Claude, qui ne sert que ce
            que tu lances).
          </span>
        </span>
      </label>
      {lends && <AuthorLimit id="ma-limite" value={limit} onChange={setLimit} disabled={busy} />}
      <button type="submit" className="btn btn-sm w-fit" disabled={busy || value === undefined}>
        Enregistrer
      </button>
    </form>
  );
}
