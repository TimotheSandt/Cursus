"use client";

import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { filterModels, findModel, modelId, modelLabel, priceText } from "@/lib/models";
import { useConnectionModels } from "@/lib/useConnectionModels";

type Props = {
  id: string;
  value: string;
  onChange: (value: string) => void;
  /** Modèles connus du fournisseur. */
  known: string[];
  /** Connexion enregistrée : permet de demander la liste au fournisseur. */
  connectionId?: number;
  placeholder?: string;
  disabled?: boolean;
  className?: string;
  /** Préviens à chaque touche, et pas seulement une fois le modèle choisi (formulaire à envoyer). */
  live?: boolean;
  /** Vider le champ remet l'ancien modèle. */
  required?: boolean;
  /** Champ d'ajout : chaque choix part dans `onChange` et le champ se vide ; le quitter n'ajoute
   * rien. `exclude` : modèles déjà ajoutés, à ne plus proposer. */
  adding?: boolean;
  exclude?: string[];
  /** Écrit à la place des prix (ex. modèles compris dans un abonnement). */
  priceNote?: string;
  /** Nom du champ, s'il n'a pas de <label>. */
  label?: string;
  /** Boutons ajoutés sur la même ligne que le champ (ex. « Tester »). */
  actions?: ReactNode;
};

/**
 * Champ « modèle » avec les modèles proposés, écrits sans tirets ; `value` et `onChange` gardent
 * l'identifiant exact. On tape pour filtrer, ou pour donner un
 * modèle qui n'est pas proposé. Le prix de chaque modèle s'affiche dans la liste, celui du modèle
 * choisi sous le champ.
 */
export function ModelPicker({
  id,
  value,
  onChange,
  known,
  connectionId,
  placeholder,
  disabled,
  className,
  live = false,
  required = false,
  adding = false,
  exclude = [],
  priceNote,
  label,
  actions,
}: Props) {
  const { models: choices, prices, ready, reload } = useConnectionModels(connectionId, known);
  const [status, setStatus] = useState<string | null>(null);
  // Texte en cours de saisie ; null : le champ montre le modèle choisi.
  const [text, setText] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const before = useRef(value);
  const list = useRef<HTMLUListElement>(null);

  const matching = text === null ? choices : filterModels(choices, text);
  const shown = matching.filter((m) => !exclude.includes(m));
  const typed = text?.trim() && findModel(choices, text) === null ? modelId(choices, text) : null;
  const custom = typed && !exclude.includes(typed) ? typed : null;
  const price = prices[value || placeholder || ""];
  const options = custom ? [...shown, custom] : shown;

  useEffect(() => {
    if (open) list.current?.querySelector('[data-active="true"]')?.scrollIntoView({ block: "nearest" });
  }, [open, active]);

  const show = () => {
    if (open || disabled) return;
    before.current = value;
    setActive(choices.indexOf(value));
    setOpen(true);
  };
  const close = () => {
    setOpen(false);
    setText(null);
  };
  const choose = (model: string) => {
    if (model !== value) onChange(model);
    close();
  };
  const type = (next: string) => {
    show();
    setText(next);
    setActive(next.trim() ? 0 : -1);
    if (live) onChange(modelId(choices, next));
  };
  /** Champ quitté : un nom complet ou inconnu du fournisseur est pris, un bout de nom est oublié. */
  const leave = () => {
    if (text !== null && !live && !adding) {
      const wanted = modelId(choices, text);
      const partial = custom !== null && shown.length > 0;
      if (!partial && (wanted || !required)) return choose(wanted);
    }
    close();
  };
  const onKeyDown = (e: KeyboardEvent) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!open) return show();
      const step = e.key === "ArrowDown" ? 1 : -1;
      setActive((a) => Math.min(options.length - 1, Math.max(0, a + step)));
    } else if (e.key === "Enter" && open) {
      e.preventDefault();
      if (options[active] !== undefined) choose(options[active]);
      else leave();
    } else if (e.key === "Escape" && open) {
      e.preventDefault();
      if (live && value !== before.current) onChange(before.current);
      close();
    }
  };

  const load = async () => {
    setStatus("Lecture de la liste…");
    try {
      const count = await reload();
      setStatus(`${count} modèle${count > 1 ? "s" : ""} chez le fournisseur.`);
    } catch (e) {
      setStatus(e instanceof Error ? e.message : String(e));
    }
  };

  return (
    <span className="grid min-w-0 gap-1">
      <span className="relative flex flex-wrap items-center gap-1">
        <input
          id={id}
          role="combobox"
          aria-label={label}
          aria-expanded={open}
          aria-controls={`${id}-choices`}
          aria-autocomplete="list"
          aria-activedescendant={open && options[active] !== undefined ? `${id}-choice-${active}` : undefined}
          spellCheck={false}
          autoComplete="off"
          title={value || placeholder}
          placeholder={placeholder?.includes(" ") ? placeholder : placeholder && modelLabel(placeholder)}
          value={text ?? modelLabel(value)}
          disabled={disabled}
          onFocus={(e) => e.target.select()}
          onClick={show}
          onChange={(e) => type(e.target.value)}
          onKeyDown={onKeyDown}
          onBlur={leave}
          className={className}
        />
        {actions}
        {open && (
          <span
            // Garder le champ actif : le quitter ferme la liste.
            onMouseDown={(e) => e.preventDefault()}
            // Dans un <label>, le clic irait aussi au champ, qui rouvrirait la liste.
            onClick={(e) => e.preventDefault()}
            className="absolute top-full left-0 z-30 mt-1 grid w-full min-w-64 gap-1 rounded-xl border border-zinc-300 bg-[var(--card)] p-1 shadow-lg dark:border-zinc-700"
          >
            {ready && <span className="px-3 pt-1 text-xs text-zinc-500">Prix pour 1 million de tokens</span>}
            <ul
              ref={list}
              id={`${id}-choices`}
              role="listbox"
              aria-label="Modèles proposés"
              className="max-h-64 overflow-y-auto"
            >
              {options.map((m, i) => (
                <li
                  key={m}
                  id={`${id}-choice-${i}`}
                  role="option"
                  aria-selected={m === value}
                  data-active={i === active}
                  title={m}
                  onClick={() => choose(m)}
                  className={`flex cursor-pointer flex-wrap items-center gap-x-3 rounded-lg px-3 py-1.5 text-sm hover:bg-zinc-100 dark:hover:bg-zinc-800 ${i === active ? "bg-zinc-100 dark:bg-zinc-800" : ""}`}
                >
                  <span className="min-w-0 flex-1 break-words">
                    {m === custom ? `${adding ? "Ajouter" : "Utiliser"} « ${m} »` : modelLabel(m)}
                  </span>
                  {ready && m !== custom && (
                    <span className="text-xs text-zinc-500 tabular-nums">
                      {priceNote ?? priceText(prices[m])}
                    </span>
                  )}
                  {m === value && <span aria-hidden>✓</span>}
                </li>
              ))}
              {options.length === 0 && (
                <li className="px-3 py-1.5 text-sm text-zinc-500">Tape le nom du modèle.</li>
              )}
            </ul>
            {connectionId !== undefined && (
              <button
                type="button"
                onClick={load}
                className="rounded-lg px-3 py-1.5 text-left text-xs text-zinc-500 hover:bg-zinc-100 dark:hover:bg-zinc-800"
              >
                ↻ Relire la liste du fournisseur
              </button>
            )}
            {status && (
              <span role="status" className="px-3 pb-1 text-xs text-zinc-500">
                {status}
              </span>
            )}
          </span>
        )}
      </span>
      {price && text === null && (
        <span className="text-xs font-normal text-zinc-500">
          {priceNote ?? `${priceText(price)}, par million de tokens`}
        </span>
      )}
    </span>
  );
}
