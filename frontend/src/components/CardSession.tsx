"use client";

import { useEffect, useState } from "react";
import { api, type CardGrade, type Flashcard } from "@/lib/api";
import { delayLabel, GRADES, nextQueue } from "@/lib/cards";
import { notifyLearning } from "@/lib/learning";
import { ErrorBox } from "./ErrorBox";
import { Markdown } from "./blocks/Markdown";

/**
 * Séance de cartes (maquette M10) : on retourne la carte (clic ou Espace), puis on dit si on
 * savait (touches 1, 2, 3). Une carte ratée repasse plus loin dans la séance.
 */
export function CardSession({
  title,
  cards,
  onDone,
}: {
  title: string;
  cards: Flashcard[];
  onDone: () => void;
}) {
  const [queue, setQueue] = useState(cards);
  const [flipped, setFlipped] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [stats, setStats] = useState({ reviewed: 0, xp: 0, again: 0 });
  const current = queue[0];

  const answer = (grade: CardGrade) => {
    if (!current || sending) return;
    setSending(true);
    setError(null);
    api.reviewCard(current.id, grade).then(
      (out) => {
        setSending(false);
        setFlipped(false);
        // Le bouton cliqué garde sinon le focus : Espace doit retourner la carte suivante.
        if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
        // « Je ne savais pas » : elle revient dans la séance, avec son nouvel état.
        setQueue((q) => nextQueue(q, out.card, grade === "again" && !out.practice));
        setStats((s) => ({
          reviewed: s.reviewed + 1,
          xp: s.xp + out.xp,
          again: s.again + Number(grade === "again"),
        }));
        if (out.xp) notifyLearning();
      },
      (e: unknown) => {
        setSending(false);
        setError(e instanceof Error ? e.message : String(e));
      },
    );
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      if (target && ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)) return;
      if (e.key === " " || e.key === "Enter") {
        // Espace ou Entrée sur un vrai bouton (Quitter, réponses) : on le laisse faire.
        if (target instanceof HTMLButtonElement && !target.disabled) return;
        e.preventDefault();
        setFlipped((f) => !f);
        return;
      }
      const grade = GRADES.find((g) => g.key === e.key);
      if (grade && flipped) answer(grade.grade);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  if (!current)
    return (
      <section className="card pop grid justify-items-start gap-3">
        <p className="flex items-center gap-3 font-display text-2xl font-bold">
          <span className="stamp stamp-in text-sm">Revu</span> Séance terminée
        </p>
        <p>
          {stats.reviewed} réponse{stats.reviewed > 1 ? "s" : ""} · +{stats.xp} XP
          {stats.again > 0 && ` · ${stats.again} carte${stats.again > 1 ? "s" : ""} à retravailler`}
        </p>
        <p className="text-sm text-zinc-500">
          Les cartes sues reviendront plus tard, au bon moment pour ne pas les oublier.
        </p>
        <button type="button" className="btn" onClick={onDone}>
          Retour au paquet
        </button>
      </section>
    );

  return (
    <section className="mx-auto grid w-full max-w-3xl gap-4" aria-label="Séance de cartes">
      <header className="flex items-center justify-between gap-3">
        <button type="button" className="btn btn-ghost btn-sm" onClick={onDone}>
          ✕ Quitter
        </button>
        <span className="text-sm text-zinc-500">
          {title} · encore {queue.length} carte{queue.length > 1 ? "s" : ""}
        </span>
      </header>

      <div className="flip">
        <div className="flip-inner" data-flipped={flipped}>
          <CardFace
            side="Question"
            text={current.front}
            sub={current.hint ? `Indice : ${current.hint}` : null}
            hidden={flipped}
            onFlip={() => setFlipped(true)}
          />
          <CardFace
            side="Réponse"
            text={current.back}
            sub={current.front}
            back
            hidden={!flipped}
            onFlip={() => setFlipped(false)}
          />
        </div>
      </div>
      <p className="text-center text-sm text-zinc-500">
        {current.lesson_title ? `${current.lesson_title} · ` : ""}clique ou appuie sur Espace pour retourner
      </p>

      {error && <ErrorBox message={error} />}
      <div className="flex flex-wrap justify-center gap-3" aria-label="Est-ce que tu savais ?">
        {GRADES.map((g) => (
          <button
            key={g.grade}
            type="button"
            className={g.className}
            disabled={!flipped || sending}
            onClick={() => answer(g.grade)}
            aria-keyshortcuts={g.key}
          >
            {g.label}
            <span className="text-xs font-semibold opacity-85">· {delayLabel(current.next[g.grade])}</span>
          </button>
        ))}
      </div>
      {!flipped && (
        <p className="text-center text-sm text-zinc-500">
          Cherche la réponse dans ta tête, puis retourne la carte.
        </p>
      )}
    </section>
  );
}

function CardFace({
  side,
  text,
  sub,
  back = false,
  hidden,
  onFlip,
}: {
  side: string;
  text: string;
  sub: string | null;
  back?: boolean;
  hidden: boolean;
  onFlip: () => void;
}) {
  return (
    <div
      role="button"
      onClick={onFlip}
      aria-hidden={hidden}
      tabIndex={hidden ? -1 : 0}
      className={`card flip-card flip-face ${back ? "flip-back" : ""} grid min-h-72 cursor-pointer content-center justify-items-center gap-4 border-2 px-8 py-10 text-center`}
    >
      <span className="eyebrow">{side}</span>
      <div className="flip-text font-display text-3xl font-bold text-indigo-700 sm:text-4xl dark:text-indigo-200">
        <Markdown>{text}</Markdown>
      </div>
      {sub && (
        <div className="text-sm text-zinc-500">
          <Markdown>{sub}</Markdown>
        </div>
      )}
    </div>
  );
}
