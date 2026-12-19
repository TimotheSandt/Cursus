import Link from "next/link";

/** Les deux façons de réviser, sous l'entrée « Révisions » du menu. */
export function RevisionTabs({ current }: { current: "erreurs" | "cartes" }) {
  return (
    <nav className="flex gap-2" aria-label="Révisions">
      <Link href="/erreurs" className="chip" aria-current={current === "erreurs" ? "page" : undefined}>
        🔁 Carnet d&apos;erreurs
      </Link>
      <Link href="/cartes" className="chip" aria-current={current === "cartes" ? "page" : undefined}>
        🃏 Cartes de mémorisation
      </Link>
    </nav>
  );
}
