"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useState } from "react";
import { api, type CardInput, type Deck, type Flashcard } from "@/lib/api";
import { dayLabel, deckShares, sessionLabel, STATUS_LABELS } from "@/lib/cards";
import { usePolling, useResource } from "@/lib/useResource";
import { CardSession } from "./CardSession";
import { ErrorBox } from "./ErrorBox";
import { Markdown } from "./blocks/Markdown";

const STATUS_TAGS: Record<Flashcard["status"], string> = {
  new: "tag",
  learning: "tag tag-sun",
  known: "tag tag-moss",
};

/** Paquet de cartes d'un cours (maquette M10) : séance, génération par l'IA, cartes ajoutées. */
export function CardDeckView() {
  const { id } = useParams<{ id: string }>();
  const courseId = Number(id);
  const {
    data: deck,
    error: loadError,
    reload,
    setData,
  } = useResource(useCallback(() => api.getDeck(courseId), [courseId]));
  const [session, setSession] = useState<Flashcard[] | null>(null);
  const [actionError, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  usePolling(deck?.generating ?? false, reload);

  if (!deck)
    return loadError ? (
      <ErrorBox message={loadError} onRetry={reload} />
    ) : (
      <p className="text-zinc-500">Chargement…</p>
    );

  if (session)
    return (
      <CardSession
        title={deck.course_title}
        cards={session}
        onDone={() => {
          setSession(null);
          reload();
        }}
      />
    );

  const run = (action: () => Promise<unknown>) => {
    setError(null);
    action().then(
      () => reload(),
      (e: unknown) => setError(e instanceof Error ? e.message : String(e)),
    );
  };
  const start = () => {
    setError(null);
    api.getCardSession(courseId).then(
      (found) => (found.cards.length ? setSession(found.cards) : reload()),
      (e: unknown) => setError(e instanceof Error ? e.message : String(e)),
    );
  };
  const generate = () => {
    setError(null);
    api
      .generateCards(courseId)
      .then(setData, (e: unknown) => setError(e instanceof Error ? e.message : String(e)));
  };

  const label = sessionLabel(deck);
  const shares = deckShares(deck.counts);
  const owner = deck.role === "owner";
  // Jour local (AAAA-MM-JJ) du navigateur.
  const today = new Date().toLocaleDateString("sv-SE");

  return (
    <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_300px]">
      <div className="grid content-start gap-6">
        <header className="grid gap-2">
          <p className="eyebrow">
            <Link href={`/courses/${deck.course_id}`} className="hover:underline">
              {deck.course_title}
            </Link>{" "}
            · paquet de cartes
          </p>
          <h1 className="text-4xl font-bold">Cartes de mémorisation</h1>
          <div className="mt-2 flex flex-wrap items-center gap-3">
            {label ? (
              <button type="button" className="btn btn-rust" onClick={start}>
                {label}
              </button>
            ) : (
              deck.cards.length > 0 && <p className="text-zinc-500">Rien à revoir pour l&apos;instant. 🎉</p>
            )}
            <button type="button" className="btn btn-ghost" onClick={() => setAdding((a) => !a)}>
              ＋ Ajouter une carte
            </button>
          </div>
        </header>

        {actionError && <ErrorBox message={actionError} />}
        {adding && (
          <CardForm
            title={owner ? "Nouvelle carte du cours" : "Nouvelle carte (pour toi seul)"}
            onCancel={() => setAdding(false)}
            onSave={(card) =>
              api.addCard(courseId, card).then(() => {
                setAdding(false);
                reload();
              })
            }
          />
        )}

        <GenerateBox deck={deck} onGenerate={generate} />

        {deck.cards.length > 0 && (
          <section className="grid gap-3" aria-labelledby="cartes">
            <h2 id="cartes" className="text-2xl font-bold">
              Les {deck.cards.length} cartes
            </h2>
            <ul className="grid gap-3">
              {deck.cards.map((card) => (
                <CardRow
                  key={card.id}
                  card={card}
                  onEdit={(input) => api.editCard(card.id, input).then(reload)}
                  onDelete={() => {
                    if (window.confirm("Supprimer cette carte ?")) run(() => api.deleteCard(card.id));
                  }}
                />
              ))}
            </ul>
          </section>
        )}
      </div>

      <aside className="grid content-start gap-4" aria-label="Où en est le paquet">
        <div className="card grid gap-2">
          <h2 className="font-sans text-base font-bold">Où en est le paquet</h2>
          <p className="flex justify-between">
            <span>Maîtrisées</span>
            <span className="tag tag-moss">{deck.counts.known}</span>
          </p>
          <p className="flex justify-between">
            <span>En apprentissage</span>
            <span className="tag tag-sun">{deck.counts.learning}</span>
          </p>
          <p className="flex justify-between">
            <span>Nouvelles</span>
            <span className="tag">{deck.counts.new}</span>
          </p>
          <div className="bar flex" aria-hidden="true">
            <span style={{ width: `${shares.known}%`, borderRadius: 0 }} />
            <span style={{ width: `${shares.learning}%`, borderRadius: 0, background: "var(--sun)" }} />
          </div>
        </div>
        <div className="card grid gap-2">
          <h2 className="font-sans text-base font-bold">Prochaines révisions</h2>
          {deck.upcoming.length === 0 ? (
            <p className="text-sm text-zinc-500">Aucune révision prévue cette semaine.</p>
          ) : (
            <p className="text-sm text-zinc-500">
              {deck.upcoming
                .map((d) => `${dayLabel(d.day, today)} : ${d.count} carte${d.count > 1 ? "s" : ""}`)
                .join(" · ")}
            </p>
          )}
          <p className="text-sm text-zinc-500">
            Répétition espacée : une carte sue revient de plus en plus tard (4 jours, 10, 25…), une carte
            oubliée revient tout de suite.
          </p>
        </div>
        <p className="note-hand">5 minutes par jour suffisent. Pas de chrono.</p>
      </aside>
    </div>
  );
}

function GenerateBox({ deck, onGenerate }: { deck: Deck; onGenerate: () => void }) {
  if (deck.generating)
    return (
      <p className="card" role="status">
        ✨ L&apos;IA écrit les cartes de {deck.lessons_without_cards} leçon
        {deck.lessons_without_cards > 1 ? "s" : ""}…
      </p>
    );
  if (deck.lessons_written === 0)
    return (
      <p className="card text-zinc-500">
        Les cartes se tirent des leçons écrites : ouvre d&apos;abord une leçon du cours (ou génère-le), puis
        reviens ici. Tu peux aussi ajouter tes propres cartes.
      </p>
    );
  return (
    <div className="grid gap-2">
      {deck.error && <ErrorBox message={`Les cartes n'ont pas pu être écrites : ${deck.error}`} />}
      {deck.lessons_without_cards > 0 && (
        <div className="card flex flex-wrap items-center justify-between gap-3">
          <p>
            {deck.lessons_without_cards === deck.lessons_written
              ? `L'IA peut écrire les cartes des ${deck.lessons_written} leçons déjà écrites.`
              : `${deck.lessons_without_cards} leçon${deck.lessons_without_cards > 1 ? "s" : ""} sans cartes pour l'instant.`}
            <span className="block text-sm text-zinc-500">
              {deck.role === "owner"
                ? "3 à 8 cartes par leçon, avec ton IA économique. Tes lecteurs les verront aussi."
                : "Avec ton IA économique ; ces cartes resteront les tiennes."}
            </span>
          </p>
          <button type="button" className="btn btn-sm" onClick={onGenerate}>
            ✨ Écrire les cartes
          </button>
        </div>
      )}
    </div>
  );
}

function CardRow({
  card,
  onEdit,
  onDelete,
}: {
  card: Flashcard;
  onEdit: (input: CardInput) => Promise<unknown>;
  onDelete: () => void;
}) {
  const [editing, setEditing] = useState(false);
  if (editing)
    return (
      <li>
        <CardForm
          title="Modifier la carte"
          initial={card}
          onCancel={() => setEditing(false)}
          onSave={(input) => onEdit(input).then(() => setEditing(false))}
        />
      </li>
    );
  return (
    <li className="card grid gap-2 sm:grid-cols-2">
      <div className="grid content-start gap-1">
        <p className="eyebrow">Recto</p>
        <Markdown>{card.front}</Markdown>
      </div>
      <div className="grid content-start gap-1">
        <p className="eyebrow">Verso</p>
        <Markdown>{card.back}</Markdown>
      </div>
      <div className="flex flex-wrap items-center gap-2 text-sm sm:col-span-2">
        <span className={STATUS_TAGS[card.status]}>{STATUS_LABELS[card.status]}</span>
        {card.mine && <span className="tag tag-teal">Rien qu&apos;à toi</span>}
        {card.lesson_title && <span className="text-zinc-500">{card.lesson_title}</span>}
        {card.origin === "user" && !card.mine && <span className="text-zinc-500">· ajoutée à la main</span>}
        {card.editable && (
          <span className="ml-auto flex gap-2">
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setEditing(true)}>
              Modifier
            </button>
            <button type="button" className="btn btn-ghost btn-sm" onClick={onDelete}>
              Supprimer
            </button>
          </span>
        )}
      </div>
    </li>
  );
}

function CardForm({
  title,
  initial,
  onSave,
  onCancel,
}: {
  title: string;
  initial?: CardInput;
  onSave: (card: CardInput) => Promise<unknown>;
  onCancel: () => void;
}) {
  const [front, setFront] = useState(initial?.front ?? "");
  const [back, setBack] = useState(initial?.back ?? "");
  const [hint, setHint] = useState(initial?.hint ?? "");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  return (
    <form
      className="card grid gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        setSaving(true);
        setError(null);
        onSave({ front, back, hint }).then(
          () => setSaving(false),
          (err: unknown) => {
            setSaving(false);
            setError(err instanceof Error ? err.message : String(err));
          },
        );
      }}
    >
      <h2 className="font-sans text-base font-bold">{title}</h2>
      <label className="grid gap-1 text-sm">
        Question (recto)
        <textarea
          className="input"
          rows={2}
          maxLength={500}
          required
          value={front}
          onChange={(e) => setFront(e.target.value)}
        />
      </label>
      <label className="grid gap-1 text-sm">
        Réponse (verso)
        <textarea
          className="input"
          rows={2}
          maxLength={1000}
          required
          value={back}
          onChange={(e) => setBack(e.target.value)}
        />
      </label>
      <label className="grid gap-1 text-sm">
        Indice (facultatif)
        <input className="input" maxLength={300} value={hint} onChange={(e) => setHint(e.target.value)} />
      </label>
      <p className="text-sm text-zinc-500">Formules en LaTeX entre $…$, par exemple $U = RI$.</p>
      {error && <ErrorBox message={error} />}
      <div className="flex gap-2">
        <button type="submit" className="btn btn-sm" disabled={saving || !front.trim() || !back.trim()}>
          Enregistrer
        </button>
        <button type="button" className="btn btn-ghost btn-sm" onClick={onCancel}>
          Annuler
        </button>
      </div>
    </form>
  );
}
