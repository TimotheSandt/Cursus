"use client";

import {
  closestCenter,
  DndContext,
  type DragEndEvent,
  KeyboardSensor,
  PointerSensor,
  useSensor,
  useSensors,
} from "@dnd-kit/core";
import {
  SortableContext,
  sortableKeyboardCoordinates,
  useSortable,
  verticalListSortingStrategy,
} from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { useState } from "react";
import {
  addLine,
  AI_HOLDERS,
  changeModel,
  listDraft,
  listInput,
  moveLine,
  toggleRole,
  type AILine,
  type AIListDraft,
} from "@/lib/aiList";
import { connectionName, includedNote, providerIcon } from "@/lib/aiRoles";
import { api, type AIHolder, type AppSettings, type ConnectionTest, type FallbacksInput } from "@/lib/api";
import { isSettled, useAutoSave } from "@/lib/autosave";
import { modelLabel, readableAI } from "@/lib/models";
import { ModelPicker } from "./ModelPicker";
import { fieldBase, secondaryButton } from "./RolesForm";
import { SaveStatusLine } from "./SaveStatusLine";

const smallButton =
  "rounded-md border border-zinc-300 px-2 py-0.5 text-sm hover:bg-zinc-100 disabled:opacity-40 dark:border-zinc-700 dark:hover:bg-zinc-800";

/**
 * Toutes les IA du compte dans une seule liste, de la plus forte à la plus faible : modèle,
 * rôles et ordre des secours. Tout s'enregistre de soi-même.
 */
export function AIList({
  settings,
  onSave,
}: {
  settings: AppSettings;
  onSave: (input: FallbacksInput) => Promise<boolean>;
}) {
  const [draft, setDraft] = useState<AIListDraft>(() => listDraft(settings));
  const [seen, setSeen] = useState(settings);
  // Dernière IA retirée alors qu'elle tenait des rôles, et la liste d'avant pour revenir.
  const [removed, setRemoved] = useState<{ line: AILine; before: AILine[] } | null>(null);
  const saver = useAutoSave(onSave);
  const sensors = useSensors(
    useSensor(PointerSensor),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  );

  // Réglages changés ailleurs (connexion ajoutée, modifiée, supprimée) : la liste suit.
  if (seen !== settings && isSettled(saver.status)) {
    setSeen(settings);
    setDraft(listDraft(settings, draft.lines));
  }

  /** Change la liste et l'enregistre aussitôt. */
  const update = (patch: Partial<AIListDraft>) => {
    const next = { ...draft, ...patch };
    setDraft(next);
    saver.schedule(listInput(next));
  };
  const setLines = (lines: AILine[]) => {
    if (lines === draft.lines) return;
    setRemoved(null);
    update({ lines });
  };
  const remove = (line: AILine) => {
    setLines(draft.lines.filter((l) => l !== line));
    if (line.roles.length > 0) setRemoved({ line, before: draft.lines });
  };
  const onDragEnd = ({ active, over }: DragEndEvent) => {
    if (!over) return;
    const at = (id: unknown) => draft.lines.findIndex((l) => l.id === id);
    setLines(moveLine(draft.lines, at(active.id), at(over.id)));
  };

  return (
    <div className="grid gap-4">
      <SaveStatusLine status={saver.status} />
      <DndContext id="liste-ia" sensors={sensors} collisionDetection={closestCenter} onDragEnd={onDragEnd}>
        <SortableContext items={draft.lines.map((l) => l.id)} strategy={verticalListSortingStrategy}>
          <ol className="grid gap-2" aria-label="Tes IA, de la plus forte à la plus faible">
            {draft.lines.map((line, index) => (
              <Line
                key={line.id}
                line={line}
                index={index}
                total={draft.lines.length}
                settings={settings}
                onMove={(to) => setLines(moveLine(draft.lines, index, to))}
                onModel={(model) => setLines(changeModel(draft.lines, line.id, model))}
                onRole={(role) => setLines(toggleRole(draft.lines, line.id, role))}
                onRemove={() => remove(line)}
              />
            ))}
          </ol>
        </SortableContext>
      </DndContext>

      {removed && (
        <p
          role="status"
          className="flex flex-wrap items-center gap-2 text-sm text-amber-700 dark:text-amber-400"
        >
          {modelLabel(removed.line.model)} est retirée : plus personne pour{" "}
          {AI_HOLDERS.filter((h) => removed.line.roles.includes(h.name))
            .map((h) => `${h.icon} ${h.label}`)
            .join(", ")}
          .
          <button type="button" onClick={() => setLines(removed.before)} className={smallButton}>
            Annuler
          </button>
        </p>
      )}

      <AddLine
        settings={settings}
        onAdd={(connection_id, model) => setLines(addLine(draft.lines, { connection_id, model }))}
      />

      <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2" aria-label="Qui fait quoi">
        {AI_HOLDERS.map(({ name, icon, label, help, none }) => {
          const holder = draft.lines.find((l) => l.roles.includes(name));
          const error = name === "coach" || name === "assistant" ? undefined : settings.errors[name];
          const auto =
            name === "main" && settings.active.main ? ` : ${readableAI(settings.active.main)}` : "";
          return (
            <div key={name} className="flex min-w-0 gap-2 text-sm">
              <span aria-hidden>{icon}</span>
              <span className="grid min-w-0 content-start">
                <dt>
                  <span className="inline-block font-medium first-letter:uppercase">{label}</span>{" "}
                  <span className={holder ? "text-emerald-700 dark:text-emerald-400" : "text-zinc-500"}>
                    · {holder ? modelLabel(holder.model) : `${none}${auto}`}
                  </span>
                </dt>
                <dd className="text-xs text-zinc-500">{help}</dd>
                {error && (
                  <dd role="status" className="text-xs text-red-600">
                    ⚠️ Inutilisable : {error}
                  </dd>
                )}
              </span>
            </div>
          );
        })}
      </dl>

      <div className="grid gap-2 border-t border-dashed border-zinc-200 pt-3 dark:border-zinc-800">
        <h3 className="text-sm font-medium">Quand une IA ne répond pas</h3>
        <label className="flex items-start gap-2 text-sm">
          <input
            type="checkbox"
            checked={draft.enabled}
            onChange={(e) => update({ enabled: e.target.checked })}
            className="mt-1 accent-indigo-600"
          />
          Essayer les IA placées plus bas dans la liste, dans l&apos;ordre (panne, quota, clé refusée)
        </label>
        <label className="flex items-start gap-2 text-sm">
          <input
            type="checkbox"
            checked={draft.allowUp}
            disabled={!draft.enabled}
            onChange={(e) => update({ allowUp: e.target.checked })}
            className="mt-1 accent-indigo-600"
          />
          Si aucune ne répond, essayer aussi celles plus haut (souvent plus chères)
        </label>
        <p className="text-xs text-zinc-500">Une leçon écrite par une IA de secours porte son nom.</p>
      </div>
    </div>
  );
}

function Line({
  line,
  index,
  total,
  settings,
  onMove,
  onModel,
  onRole,
  onRemove,
}: {
  line: AILine;
  index: number;
  total: number;
  settings: AppSettings;
  onMove: (to: number) => void;
  onModel: (model: string) => void;
  onRole: (role: AIHolder) => void;
  onRemove: () => void;
}) {
  const { attributes, listeners, setNodeRef, setActivatorNodeRef, transform, transition, isDragging } =
    useSortable({ id: line.id });
  const [test, setTest] = useState<{ model: string; result: ConnectionTest | null } | null>(null);
  const conn = settings.connections.find((c) => c.id === line.connection_id);
  const name = modelLabel(line.model);
  // Un résultat ne vaut que pour le modèle testé.
  const shown = test?.model === line.model ? test : null;

  const runTest = async () => {
    const model = line.model;
    setTest({ model, result: null });
    let result: ConnectionTest;
    try {
      result = await api.testConnection(line.connection_id, model);
    } catch (e) {
      result = { ok: false, message: e instanceof Error ? e.message : String(e) };
    }
    setTest((t) => (t?.model === model ? { model, result } : t));
  };

  return (
    <li
      ref={setNodeRef}
      style={{ transform: CSS.Translate.toString(transform), transition }}
      className={`grid gap-2 rounded-xl border border-zinc-200 bg-[var(--card)] p-3 text-sm dark:border-zinc-800 ${isDragging ? "relative z-20 shadow-lg" : ""}`}
    >
      <div className="flex flex-wrap items-start gap-2">
        <button
          type="button"
          ref={setActivatorNodeRef}
          {...attributes}
          {...listeners}
          aria-label={`Déplacer ${name}`}
          title="Glisser pour changer l'ordre"
          className="h-9 cursor-grab touch-none px-1 text-xl leading-none text-zinc-400 select-none hover:text-zinc-600 active:cursor-grabbing"
        >
          ⠿
        </button>
        <span className="w-5 text-right font-mono leading-9 text-zinc-500">{index + 1}.</span>
        <div className="min-w-0 flex-1 basis-52">
          <ModelPicker
            key={line.connection_id}
            id={`ia-${line.id}`}
            label={`Modèle n°${index + 1}`}
            known={conn?.models ?? []}
            connectionId={line.connection_id}
            value={line.model}
            onChange={onModel}
            required
            priceNote={includedNote(conn?.kind)}
            className={`${fieldBase} w-full font-medium`}
          />
        </div>
        <span className="min-w-0 truncate leading-9 text-zinc-500">
          <span aria-hidden>{providerIcon(conn?.kind ?? "")}</span>{" "}
          {conn ? connectionName(conn, settings) : "?"}
          {conn && !conn.complete && <span className="text-amber-600"> (à compléter)</span>}
        </span>
        <span className="ml-auto flex h-9 items-center gap-1">
          <button type="button" disabled={shown?.result === null} onClick={runTest} className={smallButton}>
            Tester
          </button>
          <button
            type="button"
            aria-label={`Monter ${name}`}
            disabled={index === 0}
            onClick={() => onMove(index - 1)}
            className={smallButton}
          >
            ↑
          </button>
          <button
            type="button"
            aria-label={`Descendre ${name}`}
            disabled={index === total - 1}
            onClick={() => onMove(index + 1)}
            className={smallButton}
          >
            ↓
          </button>
          <button
            type="button"
            aria-label={`Retirer ${name}`}
            title={total === 1 ? "Il faut garder au moins une IA" : undefined}
            disabled={total === 1}
            onClick={onRemove}
            className={smallButton}
          >
            ✕
          </button>
        </span>
      </div>
      <div className="flex flex-wrap gap-1.5" role="group" aria-label={`Rôles de ${name}`}>
        {AI_HOLDERS.map((h) => {
          const on = line.roles.includes(h.name);
          return (
            <button
              key={h.name}
              type="button"
              aria-pressed={on}
              title={h.help}
              onClick={() => onRole(h.name)}
              className={`rounded-full border px-2.5 py-0.5 text-xs ${
                on
                  ? "border-indigo-600 bg-indigo-600 font-medium text-white"
                  : "border-zinc-200 text-zinc-500 hover:border-indigo-400 dark:border-zinc-800"
              }`}
            >
              <span aria-hidden>{h.icon}</span> {h.label}
            </button>
          );
        })}
      </div>
      {shown && (
        <p
          role="status"
          className={
            shown.result === null ? "text-zinc-500" : shown.result.ok ? "text-emerald-600" : "text-red-600"
          }
        >
          {shown.result === null
            ? "Test en cours…"
            : `${shown.result.ok ? "✅" : "❌"} ${shown.result.message}`}
        </p>
      )}
    </li>
  );
}

/** Ajoute un autre modèle d'une connexion, en bas de la liste. */
function AddLine({
  settings,
  onAdd,
}: {
  settings: AppSettings;
  onAdd: (connectionId: number, model: string) => void;
}) {
  const [chosen, setChosen] = useState("");
  const [model, setModel] = useState("");
  const conn = settings.connections.find((c) => String(c.id) === chosen);
  return (
    <div className="flex flex-wrap items-end gap-2">
      <label className="grid gap-1 text-sm" htmlFor="ajout-connexion">
        Ajouter un autre modèle
        <select
          id="ajout-connexion"
          value={conn ? chosen : ""}
          onChange={(e) => {
            setChosen(e.target.value);
            setModel("");
          }}
          className={fieldBase}
        >
          <option value="">choisir une connexion…</option>
          {settings.connections.map((c) => (
            <option key={c.id} value={c.id}>
              {connectionName(c, settings)}
            </option>
          ))}
        </select>
      </label>
      {conn && (
        <>
          <div className="grid gap-1 text-sm">
            <label htmlFor="ajout-modele">Modèle</label>
            <ModelPicker
              key={conn.id}
              id="ajout-modele"
              known={conn.models}
              connectionId={conn.id}
              placeholder={conn.model}
              value={model}
              onChange={setModel}
              live
              priceNote={includedNote(conn.kind)}
              className={fieldBase}
            />
          </div>
          <button
            type="button"
            onClick={() => {
              onAdd(conn.id, model || conn.model);
              setChosen("");
              setModel("");
            }}
            className={secondaryButton}
          >
            Ajouter
          </button>
        </>
      )}
    </div>
  );
}
