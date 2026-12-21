"use client";

import { useState } from "react";
import { api, type OpenAnswerGrade } from "@/lib/api";
import type { OpenAnswerBlock } from "@/lib/blocks";
import { buttonClass, type ExerciseProps } from "./Feedback";
import { useGrader, useLessonId } from "./LessonContext";
import { Markdown } from "./Markdown";
import { RealImage } from "./RealImage";

const MAX_CHARS = 6000;

const STATUS: Record<OpenAnswerGrade["points"][number]["status"], { icon: string; label: string }> = {
  trouve: { icon: "✓", label: "trouvé" },
  partiel: { icon: "≈", label: "en partie" },
  manque: { icon: "✗", label: "manqué" },
};

const METHOD: Record<OpenAnswerGrade["method"], string> = {
  bonne: "Bonne démarche",
  a_ameliorer: "Démarche à améliorer",
  absente: "Démarche absente",
};

const CONFIDENCE: Record<OpenAnswerGrade["confidence"], string> = {
  haute: "sûre d'elle",
  moyenne: "moyennement sûre",
  basse: "peu sûre",
};

function List({ title, items }: { title: string; items: string[] }) {
  if (items.length === 0) return null;
  return (
    <div>
      <p className="font-semibold">{title}</p>
      <ul className="ml-5 list-disc">
        {items.map((item, i) => (
          <li key={i}>{item}</li>
        ))}
      </ul>
    </div>
  );
}

/** Bilan de la correction : éléments trouvés ou non, trouvailles, sur-analyse, démarche, doutes. */
export function GradeReport({ block, grade }: { block: OpenAnswerBlock; grade: OpenAnswerGrade }) {
  return (
    <div role="status" className={`pop mt-3 grid gap-3 text-sm ${grade.correct ? "panel-ok" : "panel-ko"}`}>
      <div className="flex flex-wrap items-center gap-3">
        {grade.correct && <span className="stamp stamp-in">Juste</span>}
        <p className="font-display text-lg font-bold">
          {grade.score}/100 · {grade.found} trouvé{grade.found > 1 ? "s" : ""}
          {grade.partial > 0 && `, ${grade.partial} en partie`} sur {grade.total}
        </p>
      </div>
      <p>{grade.summary}</p>
      <ul className="grid gap-1">
        {grade.points.map((p) => (
          <li key={p.index} className="flex gap-2" data-status={p.status}>
            <span aria-label={STATUS[p.status].label} className="font-bold">
              {STATUS[p.status].icon}
            </span>
            <span>
              <strong>{block.expected[p.index]}</strong> : {p.comment}
            </span>
          </li>
        ))}
      </ul>
      <List title="Ce que tu as vu en plus (juste)" items={grade.extra} />
      <List title="Sur-analyse : affirmé sans appui suffisant" items={grade.overanalysis} />
      <List title="Erreurs" items={grade.errors} />
      <p>
        <strong>{METHOD[grade.method]}</strong> : {grade.method_comment}
      </p>
      <div>
        <p className="font-semibold">
          Où cette correction peut se tromper (l&apos;IA est {CONFIDENCE[grade.confidence]})
        </p>
        {grade.doubts.length > 0 ? (
          <ul className="ml-5 list-disc">
            {grade.doubts.map((d, i) => (
              <li key={i}>{d}</li>
            ))}
          </ul>
        ) : (
          <p>Aucun doute signalé. Garde quand même ton esprit critique.</p>
        )}
      </div>
      <details>
        <summary className="cursor-pointer font-semibold">Réponse modèle</summary>
        <Markdown>{block.model_answer}</Markdown>
      </details>
    </div>
  );
}

/**
 * Question à réponse ouverte : l'élève écrit, l'IA de son compte corrige. Sans IA (ou si
 * elle échoue), l'élève peut se corriger lui-même avec la réponse modèle.
 */
export function OpenAnswerBlockView({ block, onAnswered }: ExerciseProps<OpenAnswerBlock>) {
  const lessonId = useLessonId();
  const grader = useGrader();
  // Sans leçon ni correcteur (aperçu), pas de correction par l'IA : on se corrige soi-même.
  const cannotGrade = grader === null && lessonId === null;
  const [value, setValue] = useState("");
  const [grading, setGrading] = useState(false);
  const [grade, setGrade] = useState<OpenAnswerGrade | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selfCheck, setSelfCheck] = useState<boolean | null>(null);
  const [showModel, setShowModel] = useState(false);
  const done = grade !== null || selfCheck !== null;
  const answer = value.trim();

  const submit = async () => {
    if (!answer || grading || done || cannotGrade) return;
    setGrading(true);
    setError(null);
    try {
      const out = grader
        ? await grader(block, answer)
        : await api.gradeOpenAnswer(lessonId as number, block, answer);
      setGrade(out);
      onAnswered(out.correct, answer);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setGrading(false);
    }
  };

  const selfGrade = (ok: boolean) => {
    setSelfCheck(ok);
    onAnswered(ok, answer);
  };

  return (
    <div>
      {block.image && (
        <div className="mb-3">
          <RealImage image={block.image} />
        </div>
      )}
      <Markdown>{block.prompt}</Markdown>
      <form
        className="mt-3 grid gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
      >
        <textarea
          aria-label="Ta réponse"
          className="input min-h-36"
          value={value}
          maxLength={MAX_CHARS}
          disabled={grading || done}
          onChange={(e) => setValue(e.target.value)}
          placeholder="Écris tout ce que tu trouves, et comment tu l'as trouvé."
        />
        {!done && (
          <div className="flex flex-wrap items-center gap-2">
            <button type="submit" className={buttonClass} disabled={!answer || grading || cannotGrade}>
              {grading ? "Correction en cours…" : "Faire corriger par l'IA"}
            </button>
            {(error || cannotGrade) && !showModel && (
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => setShowModel(true)}
                disabled={!answer}
              >
                Me corriger moi-même
              </button>
            )}
          </div>
        )}
      </form>
      {error && !done && <p className="mt-2 text-sm text-amber-600">La correction a échoué : {error}</p>}
      {showModel && !grade && (
        <div className="mt-3 grid gap-2 text-sm">
          <p className="font-semibold">Ce qui était attendu</p>
          <ul className="ml-5 list-disc">
            {block.expected.map((e, i) => (
              <li key={i}>{e}</li>
            ))}
          </ul>
          <p>
            <strong>Démarche :</strong> {block.method}
          </p>
          <Markdown>{block.model_answer}</Markdown>
          {selfCheck === null ? (
            <div className="flex gap-2">
              <button type="button" className={buttonClass} onClick={() => selfGrade(true)}>
                J&apos;avais l&apos;essentiel
              </button>
              <button type="button" className="btn btn-ghost" onClick={() => selfGrade(false)}>
                Pas encore
              </button>
            </div>
          ) : (
            <p className={selfCheck ? "panel-ok" : "panel-ko"}>
              {selfCheck ? "Noté comme réussi." : "Noté à revoir : elle reviendra dans ton carnet d'erreurs."}
            </p>
          )}
        </div>
      )}
      {grade && <GradeReport block={block} grade={grade} />}
    </div>
  );
}
