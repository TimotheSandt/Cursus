"use client";

import Link from "next/link";
import { useCallback, useState, type FormEvent } from "react";
import { api, levelRange, type MemoryNote } from "@/lib/api";
import { NOTE_LABELS, SOURCE_LABELS, groupNotes, trustLabel } from "@/lib/profile";
import { useResource } from "@/lib/useResource";
import { useAuth } from "./AuthProvider";
import { buttonClass } from "./blocks/Feedback";
import { BadgesSection } from "./BadgesSection";
import { ErrorBox } from "./ErrorBox";
import { SuggestPanel, SuggestionItem } from "./SuggestPanel";

type PersonalKind = "preference" | "skill" | "difficulty";
const input =
  "min-w-0 rounded-lg border border-zinc-300 px-3 py-1.5 text-sm dark:border-zinc-700 dark:bg-zinc-900";

/** Profil d'apprenant : ce que l'IA sait de toi, ta progression, tes suggestions. */
export function ProfileView() {
  const { data: profile, error: loadError, reload } = useResource(useCallback(() => api.getProfile(), []));
  const { user } = useAuth();
  const [kind, setKind] = useState<PersonalKind>("preference");
  const [text, setText] = useState("");
  const [domain, setDomain] = useState("");
  const [actionError, setActionError] = useState<string | null>(null);
  const error = loadError ?? actionError;

  const act = async (action: () => Promise<unknown>) => {
    setActionError(null);
    try {
      await action();
      reload();
      return true;
    } catch (e) {
      setActionError(e instanceof Error ? e.message : String(e));
      return false;
    }
  };

  const add = async (e: FormEvent) => {
    e.preventDefault();
    if (text.trim().length < 2) return;
    if (await act(() => api.addNote(kind, text.trim(), domain.trim()))) {
      setText("");
      setDomain("");
    }
  };

  if (!profile)
    return error ? (
      <ErrorBox message={error} onRetry={reload} />
    ) : (
      <p className="text-zinc-500">Chargement…</p>
    );

  return (
    <>
      <header className="grid gap-2">
        <h1 className="text-3xl font-bold tracking-tight">Mon profil d&apos;apprenant</h1>
        {user && <p className="text-sm text-zinc-500">Compte : {user.email}</p>}
        <p className="text-zinc-600 dark:text-zinc-400">
          Ce que l&apos;IA retient de toi pour écrire tes prochains cours et adapter les leçons. Tu peux tout
          corriger. Pour un bilan, demande à l&apos;
          <Link href="/assistant" className="text-indigo-600 hover:underline">
            assistant
          </Link>
          .
        </p>
      </header>
      {error && <ErrorBox message={error} />}

      <BadgesSection />

      <section className="grid gap-3">
        <h2 className="text-xl font-semibold">🧠 Mémoire</h2>
        {profile.notes.length === 0 && (
          <p className="text-sm text-zinc-500">
            Rien pour l&apos;instant. Dis comment tu aimes apprendre, ce que tu sais déjà : l&apos;IA
            s&apos;en servira.
          </p>
        )}
        {groupNotes(profile.notes).map(([group, notes]) => (
          <div key={group} className="grid gap-1">
            <h3 className="text-sm font-medium text-zinc-500">{NOTE_LABELS[group]}</h3>
            <ul className="grid gap-1">
              {notes.map((n) => (
                <NoteItem key={n.id} note={n} onDelete={() => act(() => api.deleteNote(n.id))} />
              ))}
            </ul>
          </div>
        ))}
        <form onSubmit={add} className="flex flex-wrap items-end gap-2" aria-label="Ajouter à ma mémoire">
          <select
            aria-label="Type"
            value={kind}
            onChange={(e) => setKind(e.target.value as PersonalKind)}
            className={input}
          >
            <option value="preference">{NOTE_LABELS.preference}</option>
            <option value="skill">{NOTE_LABELS.skill}</option>
            <option value="difficulty">{NOTE_LABELS.difficulty}</option>
          </select>
          <input
            aria-label="Note"
            value={text}
            onChange={(e) => setText(e.target.value)}
            maxLength={600}
            placeholder="Ex. : j'apprends mieux avec des schémas"
            className={`${input} flex-1`}
          />
          {kind !== "preference" && (
            <input
              aria-label="Domaine"
              value={domain}
              onChange={(e) => setDomain(e.target.value)}
              maxLength={100}
              placeholder="Domaine (facultatif)"
              className={`${input} w-40`}
            />
          )}
          <button type="submit" className={buttonClass} disabled={text.trim().length < 2}>
            Ajouter
          </button>
        </form>
      </section>

      <section className="grid gap-3">
        <h2 className="text-xl font-semibold">📈 Progression</h2>
        {profile.courses.length === 0 ? (
          <p className="text-sm text-zinc-500">Aucun cours pour l&apos;instant.</p>
        ) : (
          <ul className="grid gap-2 text-sm">
            {profile.courses.map((c) => (
              <li key={c.course_id} className="rounded-lg border border-zinc-200 p-3 dark:border-zinc-800">
                <Link
                  href={`/courses/${c.course_id}`}
                  className="font-medium text-indigo-600 hover:underline"
                >
                  {c.title}
                </Link>{" "}
                <span className="text-zinc-500">
                  · {levelRange(c.level, c.level_end)} · {c.lessons_done}/{c.lessons_total} leçons
                </span>
                {c.tests.length > 0 && (
                  <p className="mt-1 text-xs">
                    {c.tests.map((t) => `${t.passed ? "✅" : "🔁"} ${t.title} : ${t.percent} %`).join(" · ")}
                  </p>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="grid gap-3">
        <h2 className="text-xl font-semibold">🤝 Confiance sur le contenu</h2>
        <p className="text-sm text-zinc-500">
          Quand tu signales une erreur, l&apos;IA vérifie. Plus tes remarques sont justes dans un domaine,
          plus elle te fait confiance sur les points difficiles à trancher. En tout :{" "}
          {trustLabel(profile.trust_overall)}.
        </p>
        {profile.trust.length > 0 && (
          <ul className="grid gap-1 text-sm">
            {profile.trust.map((t) => (
              <li key={t.domain ?? "?"}>
                <strong>{t.domain ?? "?"}</strong> : {trustLabel(t)}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="grid gap-3">
        <h2 className="text-xl font-semibold">💡 Mes suggestions</h2>
        <SuggestPanel />
        {profile.suggestions.some((s) => s.lesson_id !== null) && (
          <details className="text-sm">
            <summary className="cursor-pointer text-zinc-500">Sur les leçons</summary>
            <ul className="mt-2 grid gap-2">
              {profile.suggestions
                .filter((s) => s.lesson_id !== null)
                .map((s) => (
                  <SuggestionItem key={s.id} suggestion={s} />
                ))}
            </ul>
          </details>
        )}
      </section>

      {user?.is_admin && <GlobalMemory />}
    </>
  );
}

function NoteItem({ note, onDelete }: { note: MemoryNote; onDelete: () => void }) {
  return (
    <li className="flex items-start gap-2 rounded-lg bg-zinc-100 px-3 py-2 text-sm dark:bg-zinc-900">
      <span className="flex-1">
        {note.domain && <span className="text-zinc-500">[{note.domain}] </span>}
        {note.text}
        <span className="ml-2 text-xs text-zinc-500">({SOURCE_LABELS[note.source]})</span>
      </span>
      <button
        type="button"
        onClick={onDelete}
        className="text-zinc-500 hover:text-red-600"
        aria-label={`Oublier : ${note.text}`}
      >
        ✕
      </button>
    </li>
  );
}

/** Mémoire commune à tous les comptes, visible et nettoyable par l'administrateur. */
function GlobalMemory() {
  const { data: notes, error, reload } = useResource(useCallback(() => api.globalMemory(), []));
  return (
    <section className="grid gap-3">
      <h2 className="text-xl font-semibold">🌍 Mémoire commune (administrateur)</h2>
      <p className="text-sm text-zinc-500">
        Bonnes pratiques et corrections validées, utilisées pour les cours de tout le monde. Retire ce qui ne
        doit pas y être.
      </p>
      {error && <ErrorBox message={error} onRetry={reload} />}
      {notes && notes.length === 0 && <p className="text-sm text-zinc-500">Vide.</p>}
      <ul className="grid gap-1">
        {notes?.map((n) => (
          <NoteItem
            key={n.id}
            note={n}
            onDelete={() => {
              void api.deleteGlobalNote(n.id).then(reload);
            }}
          />
        ))}
      </ul>
    </section>
  );
}
