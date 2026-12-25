import type { CoursePath } from "@/lib/levels";
import { type PathNode, PathView } from "./PathView";

/**
 * Suite d'un parcours qui se sépare (NIV-07) : après le tronc commun, une colonne par chemin.
 * On en suit un, dans l'ordre qu'on veut ; les autres restent ouverts.
 */
export function CourseForks({
  paths,
  chosen,
  choosing,
  nodes,
}: {
  paths: CoursePath[];
  /** Chemin où en est l'élève (null : aucun commencé). */
  chosen: string | null;
  /** Tronc commun validé, aucun chemin commencé. */
  choosing: boolean;
  nodes: (path: CoursePath) => PathNode[];
}) {
  return (
    <section id="chemins" aria-labelledby="titre-chemins" className="grid scroll-mt-24 gap-3">
      <div className="grid gap-1">
        <h3 id="titre-chemins" className="text-2xl font-bold">
          {choosing ? "Choisis ton chemin" : `Puis ${paths.length} chemins au choix`}
        </h3>
        <p className="text-sm text-zinc-500">
          {choosing
            ? "Tu as fini le tronc commun : ouvre le premier niveau du chemin qui te plaît. Tu pourras faire l'autre ensuite."
            : "Le parcours se sépare après le tronc commun. Un seul chemin suffit pour le finir."}
        </p>
      </div>
      <div className={`grid gap-4 sm:grid-cols-2 ${paths.length > 2 ? "xl:grid-cols-3" : ""}`}>
        {paths.map((p) => {
          const done = p.levels.every((lv) => lv.validated);
          const mine = chosen === p.name;
          return (
            <section
              key={p.name}
              aria-label={`Chemin ${p.name}`}
              className={`card grid content-start gap-2 !p-4 ${mine || choosing ? "ring-2 ring-indigo-400" : ""}`}
            >
              <p className="flex flex-wrap items-center gap-2 font-bold">
                {p.name}
                {done ? (
                  <span className="tag tag-moss">✓ terminé</span>
                ) : (
                  mine && <span className="tag tag-moss">ton chemin</span>
                )}
              </p>
              <PathView nodes={nodes(p)} label={`Niveaux du chemin ${p.name}`} compact />
            </section>
          );
        })}
      </div>
    </section>
  );
}
