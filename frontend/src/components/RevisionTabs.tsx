import Link from "next/link";

/** Les façons de réviser, sous l'entrée « Révisions » du menu. */
export function RevisionTabs({ current }: { current: "liste" | "erreurs" | "cartes" }) {
  return (
    <nav className="flex flex-wrap gap-2" aria-label="Révisions">
      <Link href="/revisions" className="chip" aria-current={current === "liste" ? "page" : undefined}>
        📋 Mes cours à réviser
      </Link>
      <Link href="/erreurs" className="chip" aria-current={current === "erreurs" ? "page" : undefined}>
        🔁 Carnet d&apos;erreurs
      </Link>
      <Link href="/cartes" className="chip" aria-current={current === "cartes" ? "page" : undefined}>
        🃏 Cartes de mémorisation
      </Link>
    </nav>
  );
}
