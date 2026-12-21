"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import { api, type KnowledgeMap, levelRange, type MapDiscipline, type MapDomain } from "@/lib/api";
import { newCourseHref } from "@/lib/ideas";
import { useResource } from "@/lib/useResource";
import { ErrorBox } from "./ErrorBox";
import { NotionList } from "./NotionsMastery";

/** Domaine ouvert par défaut : le premier qui a des cours. */
function firstDomain(map: KnowledgeMap): string | null {
  return (map.domains.find((d) => d.courses > 0) ?? map.domains[0])?.key ?? null;
}

/** Carte du savoir (maquette M03) : domaine › discipline › cours › notions. `compact` (accueil) :
 * domaines et disciplines seulement, le détail s'ouvre sur la page de la carte. */
export function KnowledgeMapView({ compact = false }: { compact?: boolean }) {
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
      {compact ? (
        <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
          <h2 className="text-2xl font-bold">🗺️ Carte du savoir</h2>
          <Link href="/carte" className="text-sm font-semibold text-indigo-600 dark:text-indigo-300">
            Cours et notions de chaque discipline →
          </Link>
        </div>
      ) : (
        <header className="grid gap-1">
          <p className="eyebrow">Ce que tu explores</p>
          <h1 className="text-4xl font-bold">Carte du savoir</h1>
          <p className="text-zinc-600 dark:text-zinc-400">
            Tes cours rangés par domaine et discipline, avec la maîtrise de chaque notion.
          </p>
        </header>
      )}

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
              <Link
                href={newCourseHref(domain.key)}
                className="font-semibold text-indigo-600 dark:text-indigo-300"
              >
                Créer un cours
              </Link>
            </p>
          ) : (
            <div className="flex flex-wrap gap-2">
              {domain.disciplines.map((d) =>
                compact ? (
                  <Link key={d.name} href="/carte" className="chip">
                    {d.name} · {d.courses.length ? `${d.courses.length} cours` : "à explorer"}
                  </Link>
                ) : (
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
                ),
              )}
            </div>
          )}
        </section>
      )}

      {!compact && domain && discipline && <DisciplinePanel domain={domain} discipline={discipline} />}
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
      <ul className="grid gap-4 md:grid-cols-2">
        {discipline.courses.map((c) => {
          const pct = c.lessons_total ? Math.round((c.lessons_completed / c.lessons_total) * 100) : 0;
          return (
            <li key={c.id} className="card grid content-start gap-4">
              <div className="grid gap-1">
                <Link
                  href={`/courses/${c.id}`}
                  className="font-display text-xl leading-tight font-bold text-indigo-600 dark:text-indigo-300"
                >
                  {c.title}
                </Link>
                <p className="text-sm text-zinc-500">
                  {levelRange(c.level, c.level_end)} · {c.lessons_completed}/{c.lessons_total} étapes ({pct}{" "}
                  %)
                </p>
              </div>
              <NotionList states={c.notions} label="Notions" limit={5} />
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
              <Link href="/catalogue" className="font-semibold text-indigo-600 dark:text-indigo-300">
                Ouvrir le catalogue
              </Link>
            </p>
          )}
          <p className="note-hand">Plus loin : d&apos;autres notions attendent leur explorateur.</p>
          <Link href={newCourseHref(domain.key, discipline.name)} className="btn btn-ghost btn-sm w-fit">
            + Créer un cours ici
          </Link>
        </li>
      </ul>
    </section>
  );
}
