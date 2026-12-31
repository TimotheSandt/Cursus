"use client";

import { useCallback, useState } from "react";
import { isChapters } from "@/lib/courseFormat";
import { api, type Course, type KeepChoice, type SourceCheck } from "@/lib/api";
import { checkedSources, sourcesPlan } from "@/lib/regenerate";
import { useResource } from "@/lib/useResource";
import { buttonClass } from "./blocks/Feedback";
import { ErrorBox } from "./ErrorBox";
import { FramingChat } from "./FramingChat";

const KEEP: { value: KeepChoice; title: string; help: string }[] = [
  {
    value: "parts",
    title: "Garder ce qui va bien",
    help: "L'IA garde telles quelles les parties qui servent encore, avec ta progression, et refait le reste.",
  },
  {
    value: "ideas",
    title: "Reprendre seulement des idées",
    help: "Tout est réécrit, en s'inspirant de ce qui était bon dans l'ancien cours.",
  },
  { value: "none", title: "Repartir de zéro", help: "L'IA ne regarde pas l'ancien cours." },
];

/**
 * Régénérer un cours (CAD-03, CAD-06 à 08) : parce que quelque chose déplaît (discussion où
 * l'élève écrit en premier), pour profiter des nouveautés de Cursus, ou parce que les sources ont
 * changé. On choisit ce que l'IA garde de l'ancien. Seulement avant de publier.
 */
export function RegeneratePanel({ course, onChange }: { course: Course; onChange: (c: Course) => void }) {
  const [open, setOpen] = useState(false);
  if (!open)
    return (
      <button type="button" onClick={() => setOpen(true)} className="btn btn-ghost btn-sm w-fit">
        🔄 Régénérer le cours
      </button>
    );
  return <RegenerateForm course={course} onChange={onChange} onClose={() => setOpen(false)} />;
}

function RegenerateForm({
  course,
  onChange,
  onClose,
}: {
  course: Course;
  onChange: (c: Course) => void;
  onClose: () => void;
}) {
  const [brief, setBrief] = useState<string | null>(null);
  const [keep, setKeep] = useState<KeepChoice>("parts");
  const [modernize, setModernize] = useState(false);
  const [generateAll, setGenerateAll] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Pages à relire, et documents ajoutés ou retirés.
  const [reread, setReread] = useState<number[] | null>(null);
  const [added, setAdded] = useState<number[]>([]);
  const [removed, setRemoved] = useState<number[]>([]);
  const { data: checks, error: checkError } = useResource(
    useCallback(
      () => (course.documents.length ? api.checkSources(course.id) : Promise.resolve<SourceCheck[]>([])),
      [course.id, course.documents.length],
    ),
  );
  const { data: mine } = useResource(useCallback(() => api.listDocuments(), []));
  // Un cours en chapitres n'a rien d'écrit à l'avance, et gère ses documents à part.
  const chapters = isChapters(course.format);

  // Par défaut, on relit les pages qui ont changé.
  const plan = sourcesPlan({
    current: course.documents.map((d) => d.id),
    checks: checks ?? [],
    reread: reread ?? checkedSources(checks ?? []),
    added,
    removed,
  });
  const others = (mine ?? []).filter(
    (d) => !course.documents.some((c) => c.id === d.id) && !added.includes(d.id),
  );
  const canStart = !!brief?.trim() || modernize || plan.changed;

  const apply = async () => {
    const done = course.lessons_completed;
    const lost =
      done > 0
        ? keep === "parts"
          ? ` Ta progression sur les parties que l'IA ne garde pas (${done} étape${done > 1 ? "s" : ""} en tout) et celle des personnes avec qui tu l'as partagé seront remises à zéro.`
          : ` Ta progression (${done} étape${done > 1 ? "s" : ""}) et celle des personnes avec qui tu l'as partagé seront remises à zéro.`
        : "";
    const hint =
      done > 0 && !chapters
        ? " Les niveaux très proches de ce que tu as déjà fait te seront signalés, pour les passer vite."
        : "";
    if (!window.confirm(`Régénérer « ${course.title} » ?${lost}${hint}`)) return;
    setBusy(true);
    setError(null);
    try {
      // Une page qui a changé est importée à nouveau : les autres cours gardent l'ancienne.
      const fresh = new Map<number, number>();
      for (const s of plan.reread) fresh.set(s.document_id, (await api.importUrl(s.url)).id);
      onChange(
        await api.regenerateCourse(
          course.id,
          {
            brief: brief ?? "",
            keep,
            modernize,
            generate_all: generateAll,
            ...(plan.changed ? { document_ids: plan.documents.map((id) => fresh.get(id) ?? id) } : {}),
          },
          course.claude_app,
        ),
      );
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setBusy(false);
    }
  };

  return (
    <section className="grid gap-4 text-sm" aria-labelledby="regenerer">
      <div className="flex items-center justify-between gap-2">
        <h3 id="regenerer" className="font-sans text-base font-bold">
          🔄 Régénérer le cours
        </h3>
        <button type="button" onClick={onClose} disabled={busy} className="text-zinc-500 hover:underline">
          Fermer
        </button>
      </div>

      <FramingChat
        topic={course.topic}
        courseId={course.id}
        disabled={busy}
        onReady={(turn) => setBrief(turn.brief ?? "")}
      />
      {brief !== null && (
        <label className="grid gap-1">
          <span className="text-zinc-600 dark:text-zinc-400">
            Nouvelle direction du cours (remplace l&apos;ancienne, modifiable) :
          </span>
          <textarea
            aria-label="Nouvelles attentes"
            value={brief}
            maxLength={3000}
            rows={Math.min(10, brief.split("\n").length + 1)}
            disabled={busy}
            onChange={(e) => setBrief(e.target.value)}
            className="input"
          />
        </label>
      )}

      <label className="flex items-start gap-2">
        <input
          type="checkbox"
          className="mt-1"
          checked={modernize}
          disabled={busy}
          onChange={(e) => setModernize(e.target.checked)}
        />
        <span>
          <span className="font-semibold">Profiter des nouveautés de Cursus</span>
          <span className="block text-zinc-500">
            {chapters
              ? "Exercices plus variés, simulations, schémas…"
              : "Chemins qui se séparent, exercices plus variés, simulations, schémas…"}
          </span>
        </span>
      </label>

      <fieldset className="grid gap-2" disabled={busy}>
        <legend className="mb-1 font-semibold">Que faire de l&apos;ancien cours ?</legend>
        {KEEP.map((k) => (
          <label key={k.value} className="flex items-start gap-2">
            <input
              type="radio"
              name="garder"
              className="mt-1"
              checked={keep === k.value}
              onChange={() => setKeep(k.value)}
            />
            <span>
              {k.title}
              <span className="block text-zinc-500">{k.help}</span>
            </span>
          </label>
        ))}
      </fieldset>

      {(course.documents.length > 0 || (!chapters && others.length > 0)) && (
        <div className="grid gap-2">
          <p className="font-semibold">Sources</p>
          {course.documents.length > 0 && !checks && !checkError && (
            <p className="text-zinc-500">Je regarde si les pages web du cours ont changé…</p>
          )}
          {checkError && <p className="text-zinc-500">Pages web pas vérifiées : {checkError}</p>}
          <ul className="grid gap-2">
            {course.documents.map((d) => {
              const check = checks?.find((c) => c.document_id === d.id);
              const gone = removed.includes(d.id);
              return (
                <li key={d.id} className="grid gap-0.5">
                  <span className="flex items-center gap-2">
                    <span className={`min-w-0 flex-1 truncate ${gone ? "line-through opacity-60" : ""}`}>
                      {d.filename}
                    </span>
                    {!chapters && (
                      <button
                        type="button"
                        disabled={busy}
                        aria-label={`${gone ? "Remettre" : "Retirer"} ${d.filename}`}
                        className="text-indigo-600 hover:underline dark:text-indigo-300"
                        onClick={() =>
                          setRemoved(gone ? removed.filter((id) => id !== d.id) : [...removed, d.id])
                        }
                      >
                        {gone ? "Remettre" : "Retirer"}
                      </button>
                    )}
                  </span>
                  {check && !gone && <SourceState check={check} />}
                  {check && !gone && (check.state === "changed" || check.state === "very_different") && (
                    <label className="flex items-center gap-2">
                      <input
                        type="checkbox"
                        disabled={busy}
                        checked={plan.reread.includes(check)}
                        onChange={(e) => {
                          const now = plan.reread.map((s) => s.document_id);
                          setReread(e.target.checked ? [...now, d.id] : now.filter((id) => id !== d.id));
                        }}
                      />
                      Reprendre la version actuelle
                    </label>
                  )}
                </li>
              );
            })}
            {added.map((id) => (
              <li key={id} className="flex items-center gap-2">
                <span className="min-w-0 flex-1 truncate">
                  {mine?.find((d) => d.id === id)?.filename} <span className="tag tag-moss">ajouté</span>
                </span>
                <button
                  type="button"
                  disabled={busy}
                  className="text-indigo-600 hover:underline dark:text-indigo-300"
                  onClick={() => setAdded(added.filter((a) => a !== id))}
                >
                  Retirer
                </button>
              </li>
            ))}
          </ul>
          {!chapters && others.length > 0 && (
            <select
              aria-label="Ajouter une source"
              className="input"
              value=""
              disabled={busy}
              onChange={(e) => e.target.value && setAdded([...added, Number(e.target.value)])}
            >
              <option value="">Ajouter un de mes documents ({others.length})…</option>
              {others.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.filename}
                </option>
              ))}
            </select>
          )}
        </div>
      )}

      {!chapters && !course.claude_app && (
        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            checked={generateAll}
            disabled={busy}
            onChange={(e) => setGenerateAll(e.target.checked)}
          />
          Générer tout le nouveau cours tout de suite
        </label>
      )}
      {error && <ErrorBox message={error} />}
      <div className="grid gap-1">
        <button
          type="button"
          className={`${buttonClass} w-fit`}
          disabled={busy || !canStart}
          onClick={() => void apply()}
        >
          {busy ? "Lancement…" : "Régénérer le cours"}
        </button>
        <p className="text-zinc-500">
          {canStart
            ? course.claude_app
              ? "Ton app écrira le nouveau plan ; l'ancien cours reste en place jusque-là."
              : "Si le nouveau plan échoue, l'ancien cours reste en place."
            : "Dis à l'IA ce que tu veux changer, coche les nouveautés ou change une source."}
        </p>
      </div>
    </section>
  );
}

const STATES: Record<SourceCheck["state"], string> = {
  same: "✓ Page inchangée",
  changed: "Page un peu modifiée depuis",
  very_different: "⚠️ Page très différente maintenant",
  unreachable: "Page introuvable maintenant : le cours garde le texte importé",
};

function SourceState({ check }: { check: SourceCheck }) {
  return (
    <span className={check.state === "very_different" ? "font-semibold" : "text-zinc-500"}>
      {STATES[check.state]}
    </span>
  );
}
