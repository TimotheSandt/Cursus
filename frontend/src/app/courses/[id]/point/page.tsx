import { Suspense } from "react";
import { CoachView } from "@/components/CoachView";

/** Point de départ d'un cours : une page à part, faite une fois avant de réviser. */
export default function Page() {
  return (
    <Suspense fallback={<p className="text-zinc-500">Chargement…</p>}>
      <CoachView point />
    </Suspense>
  );
}
