"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import { api, type KnowledgeMap, levelRange, type MapDiscipline, type MapDomain } from "@/lib/api";
import { useResource } from "@/lib/useResource";
import { ErrorBox } from "./ErrorBox";
import { MasteryTag } from "./MasteryTag";

/** Domaine ouvert par défaut : le premier qui a des cours. */
function firstDomain(map: KnowledgeMap): string | null {
  return (map.domains.find((d) => d.courses > 0) ?? map.domains[0])?.key ?? null;
}

/** Carte du savoir (maquette M03) : domaine › discipline › cours › notions. */
export function KnowledgeMapView() {
  const { data, error, reload } = useResource(useCallback(() => api.getMap(), []));
  const [domainKey, setDomainKey] = useState<string | null>(null);
  const [disciplineName, setDisciplineName] = useState<string | null>(null);

  if (error) return <ErrorBox message={error} onRetry={reload} />;
  if (!data) return <p className="text-zinc-500">Chargement…</p>;

  const domain = data.domains.find((d) => d.key === (domainKey ?? firstDomain(data))) ?? null;
  const discipline =
    domain?.disciplines.find((d) => d.name === disciplineName) ?? domain?.disciplines[0] ?? null;

  return (
    <>
      <header className="grid gap-1">
        <p className="eyebrow">Ce que tu explores</p>
        <h1 className="text-4xl font-bold">Carte du savoir</h1>
        <p className="text-zinc-600 dark:text-zinc-400">
          Tes cours rangés par domaine et discipline, avec la maîtrise de chaque notion.
        </p>
      </header>

      <section className="grid gap-3" aria-labelledby="domaines">
        <h2 id="domaines" className="eyebrow">
          1 · Domaines
        </h2>
        <ul className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {data.domains.map((d) => (
            <li key={d.key}>
              <DomainCard
                domain={d}
                selected={d.key === domain?.key}
                onSelect={() => {
                  setDomainKey(d.key);
                  setDisciplineName(null);
                }}
              />
            </li>
          ))}
        </ul>
      </section>

      {domain && (
        <section className="grid gap-3" aria-labelledby="disciplines">
          <h2 id="disciplines" className="eyebrow">
            2 · Disciplines · {domain.label}
          </h2>
          {domain.disciplines.length === 0 ? (
            <p className="card text-sm text-zinc-500">
              Rien ici pour l&apos;instant : une région à explorer.{" "}
              <Link href="/nouveau" className="font-semibold text-indigo-600">
                Créer un cours
              </Link>
            </p>
          ) : (
            <div className="flex flex-wrap gap-2">
              {domain.disciplines.map((d) => (
                <button
                  key={d.name}
                  type="button"
                  className="chip"
                  aria-pressed={d.name === discipline?.name}
                  onClick={() => setDisciplineName(d.name)}
                >
                  {d.name} ·{" "}
                  {d.courses.length
                    ? `${d.courses.length} cours`
                    : `${d.public_courses} public${d.public_courses > 1 ? "s" : ""}`}
                </button>
              ))}
            </div>
          )}
        </section>
      )}

      {domain && discipline && <DisciplinePanel domain={domain} discipline={discipline} />}
    </>
  );
}

function DomainCard({
  domain,
  selected,
  onSelect,
}: {
  domain: MapDomain;
  selected: boolean;
  onSelect: () => void;
}) {
  const explored = domain.courses > 0;
  const publics = domain.disciplines.reduce((n, d) => n + d.public_courses, 0);
  return (
    <button
      type="button"
      onClick={onSelect}
      aria-pressed={selected}
      className={`card grid w-full gap-1 text-left transition ${selected ? "ring-2 ring-indigo-500" : ""} ${
        explored ? "" : "border-dashed opacity-80"
      }`}
    >
      <span className="font-display text-lg font-bold">{domain.label}</span>
      <span className="text-sm text-zinc-500">
        {explored ? `${domain.courses} cours` : "à explorer"}
        {publics > 0 && ` · ${publics} public${publics > 1 ? "s" : ""}`}
      </span>
    </button>
  );
}

function DisciplinePanel({ domain, discipline }: { domain: MapDomain; discipline: MapDiscipline }) {
  return (
    <section className="grid gap-3" aria-labelledby="cours-carte">
      <h2 id="cours-carte" className="eyebrow">
        3 · Cours · {domain.label} › {discipline.name}
      </h2>
      <div className="flex flex-wrap items-center gap-3 text-xs text-zinc-500">
        <MasteryTag mastery="maitrise" /> <MasteryTag mastery="competent" />{" "}
        <MasteryTag mastery="decouverte" /> <MasteryTag mastery="a_venir" />
      </div>
      <ul className="grid gap-4 md:grid-cols-2">
        {discipline.courses.map((c) => {
          const mastered = c.notions.filter((n) => n.mastery === "maitrise").length;
          const pct = c.lessons_total ? Math.round((c.lessons_completed / c.lessons_total) * 100) : 0;
          return (
            <li key={c.id} className="card grid content-start gap-2">
              <Link href={`/courses/${c.id}`} className="font-display text-xl font-bold text-indigo-600">
                {c.title}
              </Link>
              <p className="text-sm text-zinc-500">
                {levelRange(c.level, c.level_end)} · {mastered}/{c.notions.length} notions maîtrisées
              </p>
              <div className="bar" aria-hidden>
                <span style={{ width: `${pct}%` }} />
              </div>
              <ul className="grid gap-1 text-sm" aria-label={`Notions de ${c.title}`}>
                {c.notions.map((n) => (
                  <li key={n.notion} className="flex items-center justify-between gap-2">
                    <span>{n.notion}</span>
                    <MasteryTag mastery={n.mastery} />
                  </li>
                ))}
              </ul>
              <Link
                href={c.next_lesson_id ? `/lessons/${c.next_lesson_id}` : `/courses/${c.id}`}
                className="btn btn-sm w-fit"
              >
                Continuer le chemin
              </Link>
            </li>
          );
        })}
        <li className="card grid content-start gap-2 border-dashed">
          {discipline.public_courses > 0 && (
            <p className="text-sm">
              {discipline.public_courses} cours public{discipline.public_courses > 1 ? "s" : ""} existe
              {discipline.public_courses > 1 ? "nt" : ""} dans cette région.{" "}
              <Link href="/catalogue" className="font-semibold text-indigo-600">
                Ouvrir le catalogue
              </Link>
            </p>
          )}
          <p className="note-hand">Plus loin : d&apos;autres notions attendent leur explorateur.</p>
          <Link href="/nouveau" className="btn btn-ghost btn-sm w-fit">
            + Créer un cours ici
          </Link>
        </li>
      </ul>
    </section>
  );
}
