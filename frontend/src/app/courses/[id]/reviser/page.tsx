import { Suspense } from "react";
import { CoachView } from "@/components/CoachView";

export default function Page() {
  return (
    <Suspense fallback={<p className="text-zinc-500">Chargement…</p>}>
      <CoachView />
    </Suspense>
  );
}
