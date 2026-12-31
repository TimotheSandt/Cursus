"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  AUTO_LEVELS,
  type PairDecision,
  type AdminBankQuestion,
  type AdminPairGroup,
  type AdminSubject,
  type AdminSubjects,
  subjectRows,
} from "@/lib/admin";
import { api } from "@/lib/api";
import { bankCost, DIFFICULTY_LABELS, THEME_INFO } from "@/lib/culture";
import { usePolling, useResource } from "@/lib/useResource";
import { ErrorBox } from "./ErrorBox";

type Place = { theme?: string; subject?: string };

const count = (n: number, word: string) => `${n} ${word}${n > 1 ? "s" : ""}`;

/** Change quand des questions sont retirées, remises, marquées ou décidées : les listes se relisent. */
const bankVersion = (data: AdminSubjects) => {
  const hidden = [...data.themes, ...data.subjects].reduce((n, s) => n + s.hidden, 0);
  return `${data.untagged}/${hidden}/${data.pairs_waiting}`;
};

/** Toute la banque de Culture G : thèmes, sujets rangés dessous, questions et réponses (ADM-09). */
export function AdminQuestions() {
  const { data, error, reload, setData } = useResource(useCallback(() => api.adminSubjects(), []));
  const [place, setPlace] = useState<Place>({});
  const [filter, setFilter] = useState("");
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  usePolling(
    [data?.review, data?.tagging, data?.doubles].some((job) => job?.status === "running"),
    reload,
  );

  const act = async (action: () => Promise<AdminSubjects | void>) => {
    setBusy(true);
    setActionError(null);
    try {
      const next = await action();
      if (next) setData(next);
      else reload();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  if (!data) return error ? <ErrorBox message={error} onRetry={reload} /> : <p>Chargement…</p>;
  const selected = data.subjects.find((s) => s.key === place.subject);
  const rowClass =
    "flex w-full items-baseline justify-between gap-2 rounded-lg py-1.5 pr-2 text-left hover:bg-[var(--soft)] aria-pressed:bg-[var(--soft)] aria-pressed:font-semibold";

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6">
      {actionError && <ErrorBox message={actionError} />}
      <Link href="/culture/redaction" className="btn w-fit max-w-full !whitespace-normal">
        ✍️ Préparer le prochain défi, écrire des questions
      </Link>
      <Review data={data} busy={busy} act={act} />
      <Doubles data={data} busy={busy} act={act} />
      <Tagging data={data} busy={busy} act={act} />
      <div className="grid items-start gap-6 md:grid-cols-[340px_minmax(0,1fr)]">
        <section className="grid min-w-0 gap-3" aria-label="Thèmes et sujets">
          <input
            type="search"
            aria-label="Chercher un sujet"
            placeholder="Chercher un sujet"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            className="input"
          />
          <div className="card grid max-h-[70vh] gap-3 overflow-y-auto !p-3">
            <button
              type="button"
              className={`${rowClass} pl-2`}
              aria-pressed={!place.theme && !place.subject}
              onClick={() => setPlace({})}
            >
              Toutes les questions
            </button>
            {data.themes.map((t) => {
              const rows = subjectRows(data.subjects, t.code, filter);
              if (filter.trim() && rows.length === 0) return null;
              return (
                <div key={t.code}>
                  <button
                    type="button"
                    className={`${rowClass} pl-2 font-semibold`}
                    aria-pressed={place.theme === t.code}
                    onClick={() => setPlace({ theme: t.code })}
                  >
                    <span>
                      <span aria-hidden>{t.icon}</span> {t.label}
                    </span>
                    <span className="text-sm font-normal text-zinc-500">{t.questions}</span>
                  </button>
                  <ul>
                    {rows.map(({ subject: s, depth }) => (
                      <li key={s.key}>
                        <button
                          type="button"
                          className={rowClass}
                          style={{ paddingLeft: `${1.25 + depth}rem` }}
                          aria-pressed={place.subject === s.key}
                          onClick={() => setPlace({ subject: s.key })}
                        >
                          <span className="min-w-0 break-words">
                            {s.name}
                            {s.personal && <span title="Vu seulement par qui l'a demandé"> 🔒</span>}
                            {!s.sorted && <span className="tag ml-1">à ranger</span>}
                          </span>
                          <span className="text-sm font-normal text-zinc-500">{s.questions}</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                </div>
              );
            })}
          </div>
        </section>
        <div className="grid min-w-0 gap-4">
          {selected && (
            <SubjectCard
              key={selected.key + selected.name}
              subject={selected}
              data={data}
              busy={busy}
              act={act}
            />
          )}
          <Questions
            key={`${place.theme}/${place.subject}`}
            place={place}
            version={bankVersion(data)}
            onChange={reload}
          />
        </div>
      </div>
    </div>
  );
}

type Act = (action: () => Promise<AdminSubjects | void>) => Promise<void>;

/** « Vérifier l'organisation » : propositions de l'IA à accepter, et ses déplacements récents. */
function Review({ data, busy, act }: { data: AdminSubjects; busy: boolean; act: Act }) {
  const [refused, setRefused] = useState<number[]>([]);
  const { review } = data;
  const waiting = data.subjects.filter((s) => !s.sorted).length;
  const chosen = (review?.proposals ?? []).map((p) => p.number).filter((n) => !refused.includes(n));
  const close = (numbers: number[]) => {
    setRefused([]);
    void act(() => api.adminAcceptReview(numbers));
  };

  return (
    <section className="card grid gap-3" aria-labelledby="rangement">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="grid min-w-0 flex-1 basis-72 gap-1">
          <h2 id="rangement" className="text-xl font-bold">
            Organisation des sujets
          </h2>
          <p className="text-sm text-zinc-500">
            L&apos;IA range chaque nouveau sujet toute seule. Les joueurs ne voient pas ces niveaux.
            {waiting > 0 && ` ${count(waiting, "sujet")} à ranger.`}
          </p>
        </div>
        {!review && (
          <div className="grid justify-items-end gap-1">
            <button
              type="button"
              className="btn"
              disabled={busy || !data.has_ai || data.subjects.length === 0}
              onClick={() => void act(async () => void (await api.adminStartReview()))}
            >
              Vérifier l&apos;organisation
            </button>
            <span className="text-sm text-zinc-500">
              {data.has_ai
                ? `Avec ton IA : ${bankCost({ count: 0, ...data })}`
                : "Il faut une IA (Réglages)."}
            </span>
          </div>
        )}
      </div>

      {review?.status === "running" && (
        <p className="panel-ok" role="status">
          L&apos;IA relit tous les sujets. Tu peux quitter la page, les propositions t&apos;attendront ici.
        </p>
      )}
      {review?.status === "failed" && (
        <div className="grid gap-2">
          <ErrorBox message={review.error ?? "La vérification a échoué."} />
          <button type="button" className="btn btn-ghost btn-sm w-fit" onClick={() => close([])}>
            OK
          </button>
        </div>
      )}
      {review?.status === "done" && (
        <div className="grid gap-3" role="status">
          {review.proposals.length === 0 ? (
            <p>Tout est bien rangé : rien à changer.</p>
          ) : (
            <>
              <p className="font-semibold">
                {count(review.proposals.length, "changement")} proposé{review.proposals.length > 1 && "s"}.
                Décoche ceux que tu ne veux pas.
              </p>
              <ul className="grid max-h-96 gap-2 overflow-y-auto">
                {review.proposals.map((p) => (
                  <li key={p.number}>
                    <label className="flex items-start gap-3">
                      <input
                        type="checkbox"
                        className="mt-1 size-5 shrink-0"
                        checked={!refused.includes(p.number)}
                        onChange={() =>
                          setRefused((r) =>
                            r.includes(p.number) ? r.filter((n) => n !== p.number) : [...r, p.number],
                          )
                        }
                      />
                      <span className="min-w-0 break-words">{p.text}</span>
                    </label>
                  </li>
                ))}
              </ul>
            </>
          )}
          <div className="flex flex-wrap gap-2">
            {review.proposals.length > 0 && (
              <button
                type="button"
                className="btn btn-sm"
                disabled={busy || chosen.length === 0}
                onClick={() => close(chosen)}
              >
                Appliquer {count(chosen.length, "changement")}
              </button>
            )}
            <button type="button" className="btn btn-ghost btn-sm" disabled={busy} onClick={() => close([])}>
              {review.proposals.length > 0 ? "Ne rien changer" : "OK"}
            </button>
          </div>
        </div>
      )}

      {data.moves.length > 0 && (
        <details>
          <summary className="cursor-pointer text-sm">Derniers déplacements ({data.moves.length})</summary>
          <ul className="mt-2 grid gap-2 text-sm">
            {data.moves.map((m) => (
              <li key={m.id} className="flex flex-wrap items-center gap-2">
                <span className="min-w-0 flex-1 basis-60 break-words">{m.text}</span>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  disabled={busy}
                  onClick={() => void act(() => api.adminUndoMove(m.id))}
                >
                  Annuler
                </button>
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}

/** « Chercher les doubles » entre les questions déjà en banque (CUL-31). */
function Doubles({ data, busy, act }: { data: AdminSubjects; busy: boolean; act: Act }) {
  const { doubles, uncompared } = data;
  const running = doubles?.status === "running";
  const cost = { count: 0, cost_usd: data.doubles_cost_usd, included_usd: data.doubles_included_usd };

  return (
    <section className="card grid gap-3" aria-labelledby="doubles">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="grid min-w-0 flex-1 basis-72 gap-1">
          <h2 id="doubles" className="text-xl font-bold">
            Questions en double
          </h2>
          <p className="text-sm text-zinc-500">
            {uncompared > 0
              ? `${count(uncompared, "question")} pas encore comparée${uncompared > 1 ? "s" : ""} aux autres.`
              : "Toutes les questions ont été comparées."}{" "}
            L&apos;IA donne sa confiance pour chaque paire. Presque identiques : la plus jouée reste,
            l&apos;autre va dans « Retirées des parties ». Même réponse à deviner sous une autre forme : les
            deux restent, jamais dans la même partie.
          </p>
        </div>
        {!running && uncompared > 0 && (
          <div className="grid justify-items-end gap-1">
            <button
              type="button"
              className="btn"
              disabled={busy || !data.has_ai || data.tagging?.status === "running"}
              onClick={() => void act(async () => void (await api.adminStartDoubles()))}
            >
              Chercher les doubles
            </button>
            <span className="text-sm text-zinc-500">
              {data.has_ai ? `Avec ton IA, au plus : ${bankCost(cost)}` : "Il faut une IA (Réglages)."}
            </span>
          </div>
        )}
      </div>
      {running && (
        <p className="panel-ok" role="status">
          {doubles.step === "tags" ? "L'IA donne d'abord des tags" : "L'IA compare les questions"} :{" "}
          {doubles.done} sur {doubles.total}. Tu peux quitter la page.
        </p>
      )}
      {doubles?.note && <p className="text-sm text-zinc-500">{doubles.note}</p>}
      {doubles?.status === "failed" && (
        <ErrorBox
          message={`${doubles.error ?? "La recherche a échoué."} Ce qui est déjà comparé est gardé.`}
        />
      )}
      {doubles && !(running && doubles.step === "tags") && (
        <p className="text-sm">
          {running ? "Pour l'instant" : "Dernière recherche"} : {count(doubles.retired, "question")} retirée
          {doubles.retired > 1 && "s"}, {count(doubles.linked, "paire")} à ne plus jouer ensemble.
        </p>
      )}
      <label className="flex flex-wrap items-center gap-2 text-sm">
        Agir sans me demander :
        <select
          className="input !w-auto"
          value={data.doubles_auto ?? "never"}
          disabled={busy}
          onChange={(e) => {
            const level = e.target.value === "never" ? null : Number(e.target.value);
            void act(() => api.adminSetDoublesAuto(level));
          }}
        >
          {AUTO_LEVELS.map((l) => (
            <option key={l.label} value={l.value ?? "never"}>
              {l.label}
            </option>
          ))}
        </select>
        <span className="text-zinc-500">En dessous, rien ne change avant ta décision.</span>
      </label>
      <Pairs waiting={data.pairs_waiting} version={bankVersion(data)} busy={busy} act={act} />
    </section>
  );
}

const PAIRS_PAGE = 20;

/** Paires dont l'IA n'était pas assez sûre : l'administrateur décide quand il veut. */
function Pairs({
  waiting,
  version,
  busy,
  act,
}: {
  waiting: number;
  version: string;
  busy: boolean;
  act: Act;
}) {
  const [open, setOpen] = useState(false);
  return (
    <div className="grid gap-3">
      <button
        type="button"
        className="btn btn-ghost btn-sm w-fit"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
      >
        {open ? "▾" : "▸"} À décider ({waiting})
      </button>
      {open &&
        (waiting === 0 ? (
          <p className="text-sm text-zinc-500">Rien à décider.</p>
        ) : (
          <PairList key={version} waiting={waiting} busy={busy} act={act} />
        ))}
    </div>
  );
}

function PairList({ waiting, busy, act }: { waiting: number; busy: boolean; act: Act }) {
  const [all, setAll] = useState(false);
  const { data, error, reload } = useResource(useCallback(() => api.adminPairs(0), []));
  const decide = (ids: number[] | null, decision: PairDecision, question?: number) =>
    void act(() => api.adminSettlePairs(ids, decision, question)).then(reload);

  if (!data) return error ? <ErrorBox message={error} onRetry={reload} /> : <p>Chargement…</p>;
  return (
    <div className="grid gap-3">
      {all ? (
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span>
            Suivre l&apos;IA pour {waiting > 1 ? `les ${waiting} groupes` : "ce groupe"}, même quand elle
            doute ?
          </span>
          <button type="button" className="btn btn-sm" disabled={busy} onClick={() => decide(null, "accept")}>
            Oui
          </button>
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => setAll(false)}>
            Non
          </button>
        </div>
      ) : (
        <button type="button" className="btn btn-ghost btn-sm w-fit" onClick={() => setAll(true)}>
          Tout accepter
        </button>
      )}
      <ul className="grid gap-3">
        {data.groups.map((g) => (
          <PairGroup key={g.pairs[0].id} group={g} busy={busy} decide={decide} />
        ))}
      </ul>
      {data.total > PAIRS_PAGE && (
        <p className="text-sm text-zinc-500">
          Les {PAIRS_PAGE} plus sûres sont affichées, les suivantes arrivent quand tu décides.
        </p>
      )}
    </div>
  );
}

/** Deux questions qui se ressemblent, ou plus : A et B, B et C, A et C se décident ensemble. */
function PairGroup({
  group: { questions, pairs },
  busy,
  decide,
}: {
  group: AdminPairGroup;
  busy: boolean;
  decide: (ids: number[], decision: PairDecision, question?: number) => void;
}) {
  const ids = pairs.map((p) => p.id);
  const many = questions.length > 2;
  const letter = (id: number) => "ABCDEF"[questions.findIndex((q) => q.id === id)];
  const extra = new Set(pairs.filter((p) => p.identical).map((p) => p.double_id));
  return (
    <li className="grid gap-3 rounded-xl border border-[var(--line)] p-3">
      {many ? (
        <div className="text-sm">
          <strong>{questions.length} questions se ressemblent.</strong>
          <ul>
            {pairs.map((p) => (
              <li key={p.id}>
                {[letter(p.double_id), letter(p.kept_id)].sort().join(" et ")} : confiance {p.confidence} %,{" "}
                {p.identical ? "presque identiques" : "même chose à deviner"}
              </li>
            ))}
          </ul>
        </div>
      ) : (
        <p className="text-sm">
          <strong>Confiance : {pairs[0].confidence} %.</strong>{" "}
          {pairs[0].identical
            ? "L'IA les trouve presque identiques et retirerait la moins jouée."
            : "L'IA pense qu'elles font deviner la même chose, et garderait les deux dans des parties différentes."}
        </p>
      )}
      <div className="grid gap-3 sm:grid-cols-2">
        {questions.map((q) => (
          <div key={q.id} className="grid content-between gap-2 rounded-lg bg-[var(--soft)] p-3 text-sm">
            <div className="grid gap-1">
              <p className="font-semibold break-words">
                {many && `${letter(q.id)}. `}
                {q.question}
              </p>
              <p className="break-words">✓ {q.choices[q.correct_index]}</p>
              <p className="text-zinc-500">
                {DIFFICULTY_LABELS[q.difficulty]} · servie {q.served} fois
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                className={`btn btn-sm ${extra.has(q.id) ? "" : "btn-ghost"}`}
                disabled={busy}
                onClick={() => decide(ids, "retire", q.id)}
              >
                Retirer celle-ci
              </button>
              {many && (
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  disabled={busy}
                  onClick={() => decide(ids, "apart", q.id)}
                >
                  Rien à voir avec les autres
                </button>
              )}
            </div>
          </div>
        ))}
      </div>
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          className={`btn btn-sm ${extra.size > 0 ? "btn-ghost" : ""}`}
          disabled={busy}
          onClick={() => decide(ids, "link")}
        >
          Garder les {many ? questions.length : "deux"}, jamais ensemble
        </button>
        <button
          type="button"
          className="btn btn-ghost btn-sm"
          disabled={busy}
          onClick={() => decide(ids, "apart")}
        >
          Rien à voir : garder les {many ? questions.length : "deux"}
        </button>
      </div>
    </li>
  );
}

/** Tags des questions d'avant les tags (CUL-30) : l'IA de l'administrateur les donne à sa demande. */
function Tagging({ data, busy, act }: { data: AdminSubjects; busy: boolean; act: Act }) {
  const { tagging, untagged } = data;
  if (untagged === 0 && !tagging) return null;
  const running = tagging?.status === "running";
  const many = untagged > 1;

  return (
    <section className="card grid gap-3" aria-labelledby="sans-tags">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="grid min-w-0 flex-1 basis-72 gap-1">
          <h2 id="sans-tags" className="text-xl font-bold">
            {count(untagged, "question")} sans tags
          </h2>
          <p className="text-sm text-zinc-500">
            Les tags servent à repérer les questions en double. Les nouvelles questions en ont d&apos;office ;
            {many ? " celles-ci datent" : " celle-ci date"} d&apos;avant.
          </p>
        </div>
        {!running && (
          <div className="grid justify-items-end gap-1">
            <button
              type="button"
              className="btn"
              disabled={busy || !data.has_ai || data.doubles?.status === "running"}
              onClick={() => void act(async () => void (await api.adminStartTagging()))}
            >
              Leur donner des tags
            </button>
            <span className="text-sm text-zinc-500">
              {data.has_ai
                ? `Avec ton IA, au plus : ${bankCost({ count: 0, cost_usd: data.tags_cost_usd, included_usd: data.tags_included_usd })}`
                : "Il faut une IA (Réglages)."}
            </span>
          </div>
        )}
      </div>
      {running && (
        <p className="panel-ok" role="status">
          L&apos;IA donne des tags : {tagging.done} sur {tagging.total}. Tu peux quitter la page.
        </p>
      )}
      {tagging?.note && <p className="text-sm text-zinc-500">{tagging.note}</p>}
      {tagging?.status === "failed" && (
        <ErrorBox
          message={`${tagging.error ?? "L'ajout des tags a échoué."} Les tags déjà donnés sont gardés.`}
        />
      )}
    </section>
  );
}

function SubjectCard({
  subject: s,
  data,
  busy,
  act,
}: {
  subject: AdminSubject;
  data: AdminSubjects;
  busy: boolean;
  act: Act;
}) {
  const [name, setName] = useState(s.name);
  const [personal, setPersonal] = useState(s.personal);
  const start = s.parent_key ? `s:${s.parent_key}` : `t:${s.theme}`;
  const [where, setWhere] = useState(start);
  const changed = name.trim() !== s.name || personal !== s.personal || where !== start;

  return (
    <form
      className="card grid gap-3"
      aria-label={`Sujet ${s.name}`}
      onSubmit={(e) => {
        e.preventDefault();
        const [kind, value] = [where.slice(0, 1), where.slice(2)];
        const parent = data.subjects.find((x) => x.key === value);
        void act(() =>
          api.adminUpdateSubject({
            key: s.key,
            ...(name.trim() !== s.name && { name: name.trim() }),
            ...(personal !== s.personal && { personal }),
            ...(where !== start &&
              (kind === "t"
                ? { theme: value, parent_key: "" }
                : { theme: parent?.theme ?? s.theme, parent_key: value })),
          }),
        );
      }}
    >
      <h2 className="text-xl font-bold break-words">{s.name}</h2>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="grid gap-1 text-sm">
          Nom
          <input className="input" value={name} maxLength={120} onChange={(e) => setName(e.target.value)} />
        </label>
        <label className="grid gap-1 text-sm">
          Rangé dans
          <select className="input" value={where} onChange={(e) => setWhere(e.target.value)}>
            {data.themes.map((t) => (
              <optgroup key={t.code} label={t.label}>
                <option value={`t:${t.code}`}>{t.label}</option>
                {subjectRows(data.subjects, t.code, "")
                  .filter(({ subject: x }) => x.key !== s.key && !x.personal)
                  .map(({ subject: x, depth }) => (
                    <option key={x.key} value={`s:${x.key}`}>
                      {"\u00a0\u00a0".repeat(depth + 1)}
                      {x.name}
                    </option>
                  ))}
              </optgroup>
            ))}
          </select>
        </label>
      </div>
      <label className="flex items-start gap-3 text-sm">
        <input
          type="checkbox"
          className="mt-0.5 size-5 shrink-0"
          checked={personal}
          onChange={() => setPersonal((p) => !p)}
        />
        Sujet personnel : vu seulement par ceux qui l&apos;ont demandé, et jamais dans les autres parties.
      </label>
      {s.other_names.length > 0 && (
        <div className="grid gap-1 text-sm">
          <span className="text-zinc-500">Aussi demandé sous le nom de :</span>
          <ul className="flex flex-wrap gap-2">
            {s.other_names.map((o) => (
              <li key={o.key} className="flex items-center gap-2">
                « {o.name} »
                <button
                  type="button"
                  className="underline"
                  disabled={busy}
                  onClick={() => void act(() => api.adminDetachSubject(o.key))}
                >
                  Séparer
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" className="btn btn-sm" disabled={busy || !changed || name.trim().length < 2}>
          Enregistrer
        </button>
        <span className="text-sm text-zinc-500">
          {s.locked ? "Rangé par toi : l'IA n'y touche plus." : "Après ça, l'IA ne le déplacera plus."}
        </span>
      </div>
    </form>
  );
}

function Questions({
  place,
  version,
  onChange,
}: {
  place: Place; /** Change quand un travail de l'IA a modifié des questions. */
  version: string;
  onChange: () => void;
}) {
  const [hidden, setHidden] = useState(false);
  const [typed, setTyped] = useState("");
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const [actionError, setActionError] = useState<string | null>(null);
  useEffect(() => {
    const timer = setTimeout(() => {
      setQuery(typed.trim());
      setOffset(0);
    }, 300);
    return () => clearTimeout(timer);
  }, [typed]);
  const { theme, subject } = place;
  const { data, error, reload } = useResource(
    useCallback(
      () => api.adminQuestions({ theme, subject, q: query, offset, hidden }),
      [theme, subject, query, offset, hidden],
    ),
  );
  // Des tags viennent d'être donnés, ou des doubles retirés : les montrer.
  const shown = useRef(version);
  useEffect(() => {
    if (shown.current === version) return;
    shown.current = version;
    reload();
  }, [version, reload]);
  // Suppression à confirmer : ces questions (une, ou toutes celles affichées).
  const [deleting, setDeleting] = useState<number[]>([]);
  const change = async (action: () => Promise<void>, gone: number) => {
    setActionError(null);
    setDeleting([]);
    try {
      await action();
      // La page est vide : revenir à celle d'avant.
      if (data?.questions.length === gone && offset > 0) setOffset(offset - 50);
      else reload();
      onChange();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : String(e));
    }
  };

  const settle = (q: AdminBankQuestion) => change(() => api.adminSettleQuestion(q.id, q.hidden), 1);
  const confirmation = (
    <div className="panel-ko grid gap-2 text-sm" role="alert">
      <p>
        Supprimer définitivement {deleting.length > 1 ? `ces ${deleting.length} questions` : "cette question"}{" "}
        ? Impossible de revenir en arrière. Une question déjà jouée reste lisible dans les anciennes parties.
      </p>
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          className="btn btn-sm"
          onClick={() => void change(() => api.adminDeleteQuestions(deleting), deleting.length)}
        >
          Supprimer
        </button>
        <button type="button" className="btn btn-ghost btn-sm" onClick={() => setDeleting([])}>
          Annuler
        </button>
      </div>
    </div>
  );

  return (
    <section className="grid min-w-0 gap-3" aria-label="Questions">
      <input
        type="search"
        aria-label="Chercher dans les questions"
        placeholder="Chercher dans ces questions et leurs réponses"
        value={typed}
        onChange={(e) => setTyped(e.target.value)}
        className="input"
      />
      <div className="flex flex-wrap gap-2" role="group" aria-label="Questions à montrer">
        {[false, true].map((h) => (
          <button
            key={String(h)}
            type="button"
            className={`btn btn-sm ${hidden === h ? "" : "btn-ghost"}`}
            aria-pressed={hidden === h}
            onClick={() => {
              setHidden(h);
              setOffset(0);
              setDeleting([]);
            }}
          >
            {h ? "Retirées des parties" : "En service"}
            {data && ` (${h ? data.hidden : data.active})`}
          </button>
        ))}
      </div>
      {(error || actionError) && <ErrorBox message={(error ?? actionError) as string} onRetry={reload} />}
      {data && hidden && (
        <p className="text-sm text-zinc-500">
          {data.total === 0
            ? "Aucune question retirée ici."
            : "Les joueurs ne voient plus ces questions. « La remettre » les remet en jeu."}
        </p>
      )}
      {data && (
        <p className="text-sm text-zinc-500" role="status">
          {count(data.total, "question")}
          {theme && ` générale${data.total > 1 ? "s" : ""} (celles des sujets sont dans chaque sujet)`}
        </p>
      )}
      {data &&
        hidden &&
        data.questions.length > 1 &&
        (deleting.length > 1 ? (
          confirmation
        ) : (
          <button
            type="button"
            className="btn btn-ghost btn-sm w-fit"
            onClick={() => setDeleting(data.questions.map((q) => q.id))}
          >
            Supprimer les {data.questions.length} affichées
          </button>
        ))}
      <ul className="grid gap-3">
        {data?.questions.map((q) => (
          <li key={q.id} className="card grid gap-2 !p-4">
            <p className="font-semibold break-words">{q.question}</p>
            <ul className="grid gap-1 text-sm">
              {q.choices.map((c, i) => (
                <li key={i} className={i === q.correct_index ? "font-semibold" : "text-zinc-500"}>
                  {i === q.correct_index ? "✓ " : "· "}
                  {c}
                  {i === q.correct_index && <span className="sr-only"> (bonne réponse)</span>}
                </li>
              ))}
            </ul>
            <p className="text-sm break-words">{q.explanation}</p>
            {q.hidden && (
              <p className="panel-ok text-sm break-words">
                {q.twin
                  ? `Retirée car presque identique à : « ${q.twin} »${q.confidence === null ? "" : ` (confiance : ${q.confidence} %)`}`
                  : "Retirée des parties."}
              </p>
            )}
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <span className="text-zinc-500">{q.tags.length > 0 ? "Tags :" : "Pas encore de tags"}</span>
              {q.tags.map((tag) => (
                <button
                  key={tag}
                  type="button"
                  className="tag"
                  title={`Chercher « ${tag} »`}
                  onClick={() => setTyped(tag)}
                >
                  {tag}
                </button>
              ))}
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2 text-sm text-zinc-500">
              <span>
                {[
                  THEME_INFO[q.theme]?.label,
                  !subject && q.subject,
                  DIFFICULTY_LABELS[q.difficulty],
                  `servie ${q.served} fois`,
                  q.human && "écrite par un humain",
                  q.reports > 0 && count(q.reports, "signalement"),
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </span>
              <span className="flex flex-wrap gap-2">
                {q.hidden && (
                  <button type="button" className="btn btn-ghost btn-sm" onClick={() => setDeleting([q.id])}>
                    Supprimer
                  </button>
                )}
                <button type="button" className="btn btn-ghost btn-sm" onClick={() => void settle(q)}>
                  {q.hidden ? "La remettre" : "Retirer"}
                </button>
              </span>
            </div>
            {deleting.length === 1 && deleting[0] === q.id && confirmation}
          </li>
        ))}
      </ul>
      {data && data.total > data.questions.length && (
        <div className="flex items-center gap-3">
          <button
            type="button"
            className="btn btn-ghost btn-sm"
            disabled={offset === 0}
            onClick={() => setOffset((o) => Math.max(0, o - 50))}
          >
            Précédentes
          </button>
          <span className="text-sm text-zinc-500">
            {offset + 1} à {offset + data.questions.length}
          </span>
          <button
            type="button"
            className="btn btn-ghost btn-sm"
            disabled={offset + 50 >= data.total}
            onClick={() => setOffset((o) => o + 50)}
          >
            Suivantes
          </button>
        </div>
      )}
    </section>
  );
}
