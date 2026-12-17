"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { api, type Lesson } from "@/lib/api";
import { isExercise } from "@/lib/blocks";
import { BlockView } from "./blocks/BlockView";
import { buttonClass } from "./blocks/Feedback";

/**
 * Lecteur de leçon : les blocs apparaissent un par un. Un exercice doit être vérifié
 * avant de continuer, comme sur Brilliant.
 */
export function LessonPlayer({ lesson, onCompleted }: { lesson: Lesson; onCompleted: (l: Lesson) => void }) {
  const blocks = lesson.blocks ?? [];
  const [revealed, setRevealed] = useState(1);
  const [answers, setAnswers] = useState<Record<number, boolean>>({});
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState<Lesson | null>(null);
  const [error, setError] = useState<string | null>(null);
  const endRef = useRef<HTMLDivElement>(null);

  const current = revealed - 1;
  const waitingForAnswer = isExercise(blocks[current]) && !(current in answers);
  const finished = revealed >= blocks.length && !waitingForAnswer;
  const total = blocks.filter(isExercise).length;
  const correct = Object.values(answers).filter(Boolean).length;

  useEffect(() => {
    if (revealed > 1) endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [revealed, finished]);

  const finish = async () => {
    setSaving(true);
    setError(null);
    try {
      const updated = await api.recordProgress(lesson.id, correct, total);
      setSaved(updated);
      onCompleted(updated);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="grid gap-6">
      <div className="h-2 overflow-hidden rounded-full bg-zinc-200 dark:bg-zinc-800" aria-hidden>
        <div
          className="h-full bg-indigo-600 transition-all"
          style={{ width: `${(revealed / blocks.length) * 100}%` }}
        />
      </div>

      {blocks.slice(0, revealed).map((block, i) => (
        <section key={i} className="animate-[fadein_.3s_ease-out]" data-block-type={block.type}>
          <BlockView block={block} onAnswered={(ok) => setAnswers((a) => (i in a ? a : { ...a, [i]: ok }))} />
        </section>
      ))}

      <div ref={endRef}>
        {!finished && !waitingForAnswer && (
          <button type="button" className={buttonClass} onClick={() => setRevealed((r) => r + 1)}>
            Continuer
          </button>
        )}
        {finished && !saved && (
          <div className="rounded-xl border border-indigo-200 bg-indigo-50 p-4 dark:border-indigo-900 dark:bg-indigo-950">
            <p className="font-semibold">Leçon terminée 🎉</p>
            {total > 0 && (
              <p className="text-sm">
                {correct} / {total} exercice{total > 1 ? "s" : ""} réussi{correct > 1 ? "s" : ""} du premier
                coup.
              </p>
            )}
            <button type="button" className={`${buttonClass} mt-3`} disabled={saving} onClick={finish}>
              {saving ? "Enregistrement…" : "Valider la leçon"}
            </button>
            {error && <p className="mt-2 text-sm text-red-600">{error}</p>}
          </div>
        )}
        {saved && (
          <div className="flex flex-wrap gap-3">
            {saved.next_lesson_id ? (
              <Link href={`/lessons/${saved.next_lesson_id}`} className={buttonClass}>
                Leçon suivante →
              </Link>
            ) : (
              <p className="font-semibold">Tu as fini le cours ! 🏆</p>
            )}
            <Link
              href={`/courses/${saved.course_id}`}
              className="rounded-lg px-4 py-2 font-medium text-indigo-600 hover:underline"
            >
              Retour au plan du cours
            </Link>
          </div>
        )}
      </div>
    </div>
  );
}
