"use client";

import Link from "next/link";
import { useCallback, useState, type ReactNode } from "react";
import { type AdminAccount, accountName, filterAccounts, passwordLink, seenText } from "@/lib/admin";
import { api } from "@/lib/api";
import { useResource } from "@/lib/useResource";
import { AdminLoginServices } from "./AdminLoginServices";
import { AdminQuestions } from "./AdminQuestions";
import { useAuth } from "./AuthProvider";
import { ErrorBox } from "./ErrorBox";

const TABS = [
  ["accounts", "Comptes"],
  ["courses", "Cours partagés"],
  ["reports", "Signalements"],
  ["questions", "Culture G"],
  ["site", "Connexion et journal"],
] as const;
type Tab = (typeof TABS)[number][0];

const plural = (n: number, word: string) => `${n} ${word}${n > 1 ? "s" : ""}`;
const day = (iso: string) =>
  new Date(iso).toLocaleDateString("fr-FR", { day: "numeric", month: "short", year: "numeric" });
const listClass = "divide-y divide-zinc-200 dark:divide-zinc-800";
const rowClass = "flex flex-wrap items-center gap-3 py-3";

/** Lance une action de l'administrateur : occupé, erreur affichée. */
function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const run = async (action: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };
  return { busy, error, run };
}

/** Espace d'administration (ADM-*) : le serveur vérifie lui aussi que le compte est admin. */
export function AdminView() {
  const { user } = useAuth();
  const [tab, setTab] = useState<Tab>("accounts");
  if (!user?.is_admin) return <ErrorBox message="Cette page est réservée à l'administrateur." />;
  return (
    <>
      <header className="grid gap-2">
        <h1 className="text-4xl font-bold">Administration</h1>
        <p className="text-zinc-500">
          Visible par toi seul. Tu n&apos;y vois ni les leçons privées, ni les discussions, ni les clés
          d&apos;IA des autres.
        </p>
      </header>
      <div role="group" aria-label="Rubriques" className="-mt-4 flex flex-wrap gap-1">
        {TABS.map(([key, label]) => (
          <button
            key={key}
            type="button"
            aria-pressed={tab === key}
            onClick={() => setTab(key)}
            className={`rounded-xl px-4 py-2 font-semibold ${
              tab === key ? "bg-[var(--navy)] text-white" : "text-zinc-500 hover:bg-[var(--soft)]"
            }`}
          >
            {label}
          </button>
        ))}
      </div>
      {tab === "accounts" && <Accounts />}
      {tab === "courses" && <SharedCourses />}
      {tab === "reports" && <Reports />}
      {tab === "questions" && <AdminQuestions />}
      {tab === "site" && <Site />}
    </>
  );
}

function StatusTag({ account }: { account: AdminAccount }) {
  if (account.is_admin) return <span className="tag">admin</span>;
  if (account.suspended) return <span className="tag">⛔ suspendu</span>;
  if (account.sharing_blocked) return <span className="tag">🔒 partage bloqué</span>;
  if (account.quiz_editor) return <span className="tag">✍️ rédacteur</span>;
  return null;
}

function Accounts() {
  const { data, error, reload, setData } = useResource(useCallback(() => api.adminAccounts(), []));
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<number | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [now] = useState(() => new Date());
  const account = data?.find((a) => a.id === selected);
  const found = data ? filterAccounts(data, query) : [];

  return (
    <div className="grid items-start gap-6 md:grid-cols-[minmax(0,1fr)_360px]">
      <section className="grid min-w-0 gap-3" aria-label="Comptes">
        <input
          type="search"
          aria-label="Chercher un compte"
          placeholder="Chercher un pseudo ou un e-mail"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          className="input"
        />
        {error && <ErrorBox message={error} onRetry={reload} />}
        {message && <p role="status">{message}</p>}
        {data && found.length === 0 && <p className="text-zinc-500">Aucun compte trouvé.</p>}
        <ul className={`card ${listClass} !p-2`}>
          {found.map((a) => (
            <li key={a.id}>
              <button
                type="button"
                aria-pressed={a.id === selected}
                onClick={() => {
                  setSelected(a.id);
                  setMessage(null);
                }}
                className="flex w-full items-center gap-3 rounded-lg p-3 text-left hover:bg-[var(--soft)] aria-pressed:bg-[var(--soft)]"
              >
                <span className="grid min-w-0 flex-1">
                  <span className="truncate font-semibold">{accountName(a)}</span>
                  <span className="text-sm break-words text-zinc-500">
                    {a.username && `${a.email} · `}
                    {seenText(a.last_seen_at, now)}
                  </span>
                </span>
                <StatusTag account={a} />
              </button>
            </li>
          ))}
        </ul>
      </section>
      {account ? (
        <AccountCard
          key={account.id}
          account={account}
          onChange={setData}
          onDeleted={() => {
            setMessage(`Compte de ${accountName(account)} supprimé.`);
            setSelected(null);
            reload();
          }}
        />
      ) : (
        <p className="text-zinc-500">Choisis un compte pour voir ce que tu peux faire.</p>
      )}
    </div>
  );
}

function AccountCard({
  account: a,
  onChange,
  onDeleted,
}: {
  account: AdminAccount;
  onChange: (accounts: AdminAccount[]) => void;
  onDeleted: () => void;
}) {
  const { busy, error, run } = useAction();
  const [deleting, setDeleting] = useState(false);
  const [link, setLink] = useState<{ url: string; hours: number } | null>(null);
  const name = accountName(a);

  const toggleSharing = () => {
    const given = a.shared > 0;
    if (
      !a.sharing_blocked &&
      given &&
      !window.confirm(
        `Bloquer le partage de ${name} ? Ses liens sont coupés et ses parcours sortent du catalogue tout de suite. Débloquer ne les remettra pas : ce sera à ${name} de les repartager.`,
      )
    )
      return;
    void run(async () =>
      onChange(await api.adminUpdateAccount(a.id, { sharing_blocked: !a.sharing_blocked })),
    );
  };

  return (
    <section className="card grid gap-4" aria-label={`Compte de ${name}`}>
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="min-w-0 text-2xl font-bold break-words">{name}</h2>
        <StatusTag account={a} />
      </div>
      <dl className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 text-sm">
        <dt className="text-zinc-500">Inscription</dt>
        <dd className="text-right">{day(a.created_at)}</dd>
        <dt className="text-zinc-500">Cours et parcours</dt>
        <dd className="text-right">{a.courses}</dd>
        <dt className="text-zinc-500">Dont partagés</dt>
        <dd className="text-right">{a.shared}</dd>
        <dt className="text-zinc-500">Personnes qui les suivent</dt>
        <dd className="text-right">{a.followers}</dd>
      </dl>
      {error && <ErrorBox message={error} />}
      {a.is_admin ? (
        <p className="text-sm text-zinc-500">
          Compte administrateur : il ne peut être ni bloqué, ni suspendu, ni supprimé ici.
        </p>
      ) : deleting ? (
        <DeleteForm account={a} onCancel={() => setDeleting(false)} onDeleted={onDeleted} />
      ) : (
        <>
          <Toggle
            checked={a.sharing_blocked}
            disabled={busy}
            onChange={toggleSharing}
            title="Bloquer le partage"
          >
            Ne peut plus publier, partager ni inviter. Ses liens s&apos;arrêtent et ses parcours sortent du
            catalogue. {name} continue d&apos;apprendre.
          </Toggle>
          <Toggle
            checked={a.quiz_editor}
            disabled={busy}
            onChange={() =>
              void run(async () =>
                onChange(await api.adminUpdateAccount(a.id, { quiz_editor: !a.quiz_editor })),
              )
            }
            title="Rédacteur de quiz"
          >
            Peut préparer le défi du lendemain et écrire des questions pour la banque, vérifiées par sa propre
            IA. Aucun autre droit d&apos;administration.{" "}
            {a.quiz_editor && a.sharing_blocked && "Sans effet tant que le partage est bloqué."}
          </Toggle>
          <Toggle
            checked={a.suspended}
            disabled={busy}
            onChange={() =>
              void run(async () => onChange(await api.adminUpdateAccount(a.id, { suspended: !a.suspended })))
            }
            title="Suspendre le compte"
          >
            Ne peut plus se connecter, et les IA que ce compte prête ou emprunte s&apos;arrêtent. Rien
            n&apos;est effacé, et tu peux annuler.
          </Toggle>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              disabled={busy}
              onClick={() =>
                void run(async () => {
                  const { token, hours } = await api.adminPasswordLink(a.id);
                  setLink({ url: passwordLink(token, window.location.origin), hours });
                })
              }
            >
              Lien de nouveau mot de passe
            </button>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setDeleting(true)}>
              Supprimer…
            </button>
          </div>
          {link && <PasswordLink {...link} name={name} />}
        </>
      )}
    </section>
  );
}

function Toggle({
  title,
  children,
  ...input
}: {
  title: string;
  children: ReactNode;
  checked: boolean;
  disabled: boolean;
  onChange: () => void;
}) {
  return (
    <label className="flex items-start gap-3">
      <input type="checkbox" className="mt-1 size-5 shrink-0" {...input} />
      <span className="grid">
        <span className="font-semibold">{title}</span>
        <span className="text-sm text-zinc-500">{children}</span>
      </span>
    </label>
  );
}

function PasswordLink({ url, hours, name }: { url: string; hours: number; name: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="grid gap-2 text-sm">
      <p>
        Envoie ce lien à {name}. Il marche une seule fois, pendant {hours} h.
      </p>
      <input
        readOnly
        aria-label="Lien de nouveau mot de passe"
        value={url}
        onFocus={(e) => e.target.select()}
        className="input"
      />
      <button
        type="button"
        className="btn btn-sm w-fit"
        onClick={async () => {
          await navigator.clipboard?.writeText(url);
          setCopied(true);
        }}
      >
        {copied ? "Copié ✓" : "Copier le lien"}
      </button>
    </div>
  );
}

function DeleteForm({
  account: a,
  onCancel,
  onDeleted,
}: {
  account: AdminAccount;
  onCancel: () => void;
  onDeleted: () => void;
}) {
  const { busy, error, run } = useAction();
  const [keep, setKeep] = useState(true);
  const [confirm, setConfirm] = useState("");
  const name = accountName(a);
  return (
    <form
      className="grid gap-3 text-sm"
      onSubmit={(e) => {
        e.preventDefault();
        void run(async () => {
          await api.adminDeleteAccount(a.id, confirm.trim(), keep);
          onDeleted();
        });
      }}
    >
      <h3 className="text-lg font-bold">Supprimer ce compte ?</h3>
      <p>
        C&apos;est définitif : ses cours, ses documents, sa progression et ses clés d&apos;IA sont effacés.
        {a.shared > 0 &&
          " Ses parcours partagés disparaissent aussi chez ceux qui les suivent. Les copies de cours déjà acceptées restent à leurs propriétaires."}{" "}
        Un cours écrit à plusieurs dont il est le créateur disparaît aussi chez ses co-auteurs.
      </p>
      {a.public > 0 && (
        <Toggle
          checked={keep}
          disabled={busy}
          onChange={() => setKeep((k) => !k)}
          title={`Garder ${a.public > 1 ? `ses ${a.public} parcours` : "son parcours"} du catalogue`}
        >
          À ton nom ; ceux qui les suivent gardent leur progression.
        </Toggle>
      )}
      <label className="grid gap-1">
        <span>
          Écris <b className="break-all">{name}</b> pour confirmer
        </span>
        <input
          value={confirm}
          autoComplete="off"
          autoCapitalize="none"
          spellCheck={false}
          onChange={(e) => setConfirm(e.target.value)}
          className="input"
        />
      </label>
      {error && <ErrorBox message={error} />}
      <div className="flex flex-wrap gap-2">
        <button type="submit" className="btn btn-rust btn-sm" disabled={busy || confirm.trim() !== name}>
          Supprimer pour toujours
        </button>
        <button type="button" className="btn btn-ghost btn-sm" onClick={onCancel}>
          Annuler
        </button>
      </div>
    </form>
  );
}

/** « Retirer » demande pourquoi : l'auteur le lira. */
function RemoveButton({
  courseId,
  label,
  initial = "",
  onDone,
}: {
  courseId: number;
  label: string;
  initial?: string;
  onDone: () => void;
}) {
  const { busy, error, run } = useAction();
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState(initial);
  if (!open)
    return (
      <button type="button" className="btn btn-ghost btn-sm" onClick={() => setOpen(true)}>
        {label}
      </button>
    );
  return (
    <form
      className="grid w-full gap-2 text-sm"
      onSubmit={(e) => {
        e.preventDefault();
        void run(async () => {
          await api.adminRemoveCourse(courseId, reason.trim());
          onDone();
        });
      }}
    >
      <label className="grid gap-1">
        Pourquoi ? L&apos;auteur lira ce message. Il garde son cours, sans pouvoir le partager.
        <input
          required
          minLength={3}
          maxLength={500}
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          className="input"
        />
      </label>
      {error && <ErrorBox message={error} />}
      <div className="flex gap-2">
        <button type="submit" className="btn btn-rust btn-sm" disabled={busy || reason.trim().length < 3}>
          {label}
        </button>
        <button type="button" className="btn btn-ghost btn-sm" onClick={() => setOpen(false)}>
          Annuler
        </button>
      </div>
    </form>
  );
}

function SharedCourses() {
  const { data, error, reload } = useResource(useCallback(() => api.adminCourses(), []));
  const action = useAction();
  return (
    <section className="grid gap-3">
      <p className="text-zinc-500">
        Les parcours du catalogue et les cours partagés par lien. Un cours privé, ou partagé seulement avec
        des comptes précis, n&apos;apparaît pas ici.
      </p>
      {error && <ErrorBox message={error} onRetry={reload} />}
      {action.error && <ErrorBox message={action.error} />}
      {data?.length === 0 && <p className="text-zinc-500">Aucun cours partagé pour l&apos;instant.</p>}
      {!!data?.length && (
        <ul className={`card ${listClass}`}>
          {data.map((c) => (
            <li key={c.id} className={rowClass}>
              <span className="grid min-w-0 flex-[1_1_240px]">
                {c.public ? (
                  <Link href={`/courses/${c.id}`} className="font-semibold hover:underline">
                    {c.title}
                  </Link>
                ) : (
                  <span className="font-semibold">{c.title}</span>
                )}
                <span className="text-sm text-zinc-500">
                  par {c.author} ·{" "}
                  {c.removed_reason
                    ? `retiré : ${c.removed_reason}`
                    : `suivi par ${plural(c.followers, "personne")}`}
                </span>
              </span>
              {c.public && <span className="tag">Catalogue</span>}
              {c.link && <span className="tag">Lien</span>}
              {c.removed_reason ? (
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  disabled={action.busy}
                  onClick={() =>
                    void action.run(async () => {
                      await api.adminAllowCourse(c.id);
                      reload();
                    })
                  }
                >
                  Autoriser de nouveau
                </button>
              ) : (
                <RemoveButton
                  courseId={c.id}
                  label={c.public ? "Retirer" : "Couper le lien"}
                  onDone={reload}
                />
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function Reports() {
  const { data, error, reload } = useResource(useCallback(() => api.adminReports(), []));
  const { busy, error: actionError, run } = useAction();
  const act = (action: () => Promise<void>) =>
    void run(async () => {
      await action();
      reload();
    });
  return (
    <section className="grid gap-3">
      {error && <ErrorBox message={error} onRetry={reload} />}
      {actionError && <ErrorBox message={actionError} />}
      {data && data.courses.length + data.questions.length === 0 && (
        <p className="text-zinc-500">Aucun signalement à traiter.</p>
      )}
      {!!data?.courses.length && (
        <div className="card">
          <h2 className="text-xl font-bold">Parcours du catalogue</h2>
          <ul className={listClass}>
            {data.courses.map((c) => (
              <li key={c.course_id} className={rowClass}>
                <span className="grid min-w-0 flex-[1_1_240px]">
                  <Link href={`/courses/${c.course_id}`} className="font-semibold hover:underline">
                    {c.title}
                  </Link>
                  <span className="text-sm text-zinc-500">
                    par {c.author} · {plural(c.reasons.length, "signalement")}
                  </span>
                  {c.reasons.map((r, i) => (
                    <span key={i} className="text-sm break-words">
                      « {r} »
                    </span>
                  ))}
                </span>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  disabled={busy}
                  onClick={() => act(() => api.adminDismissCourse(c.course_id))}
                >
                  C&apos;est bon, garder
                </button>
                <RemoveButton
                  courseId={c.course_id}
                  label="Retirer du catalogue"
                  initial={c.reasons[0]}
                  onDone={reload}
                />
              </li>
            ))}
          </ul>
        </div>
      )}
      {!!data?.questions.length && (
        <div className="card">
          <h2 className="text-xl font-bold">Questions de Culture G</h2>
          <ul className={listClass}>
            {data.questions.map((q) => (
              <li key={q.question_id} className={rowClass}>
                <span className="grid min-w-0 flex-[1_1_240px]">
                  <span className="font-semibold">{q.question}</span>
                  <span className="text-sm">
                    Réponse : {q.answer}. {q.explanation}
                  </span>
                  <span className="text-sm text-zinc-500">
                    {plural(q.reports, "signalement")}
                    {q.hidden && ", déjà retirée des parties"}
                    {q.reasons.map((r) => ` · « ${r} »`)}
                  </span>
                </span>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  disabled={busy}
                  onClick={() => act(() => api.adminSettleQuestion(q.question_id, true))}
                >
                  {q.hidden ? "La remettre" : "C'est bon, garder"}
                </button>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  disabled={busy}
                  onClick={() => act(() => api.adminSettleQuestion(q.question_id, false))}
                >
                  {q.hidden ? "Laisser retirée" : "Retirer"}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

function Site() {
  const { data, error, reload, setData } = useResource(useCallback(() => api.adminSite(), []));
  const { busy, error: actionError, run } = useAction();
  if (!data) return error ? <ErrorBox message={error} onRetry={reload} /> : null;
  return (
    <div className="grid items-start gap-6 md:grid-cols-2">
      <div className="grid min-w-0 gap-6">
        <section className="card grid gap-3">
          <h2 className="text-xl font-bold">Inscriptions et mots de passe</h2>
          {actionError && <ErrorBox message={actionError} />}
          <Toggle
            checked={data.registration_open}
            disabled={busy}
            onChange={() =>
              void run(async () =>
                setData(await api.adminSetSite({ registration_open: !data.registration_open })),
              )
            }
            title="Inscriptions ouvertes"
          >
            Décoché : plus personne ne peut créer de compte. Les comptes existants continuent.
          </Toggle>
          <Toggle
            checked={data.allow_weak_passwords}
            disabled={busy}
            onChange={() =>
              void run(async () =>
                setData(await api.adminSetSite({ allow_weak_passwords: !data.allow_weak_passwords })),
              )
            }
            title="Autoriser les mots de passe non sécurisés"
          >
            Coché : un mot de passe court ou facile à deviner est accepté (4 caractères au moins). Décoché :
            12 caractères au moins, difficiles à deviner. Les mots de passe déjà choisis ne changent pas.
          </Toggle>
        </section>
        <section className="card grid gap-2">
          <h2 className="text-xl font-bold">Journal</h2>
          {data.actions.length === 0 && (
            <p className="text-sm text-zinc-500">Tes actions d&apos;administration seront notées ici.</p>
          )}
          <ul className="grid gap-2 text-sm">
            {data.actions.map((a, i) => (
              <li key={i} className="break-words">
                <span className="text-zinc-500">{day(a.created_at)} · </span>
                {a.text}
              </li>
            ))}
          </ul>
        </section>
      </div>
      <AdminLoginServices />
    </div>
  );
}
