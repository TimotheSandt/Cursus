import { Suspense } from "react";
import { MistakesView } from "@/components/MistakesView";

export default function Page() {
  return (
    <Suspense fallback={<p className="text-zinc-500">Chargement…</p>}>
      <MistakesView />
    </Suspense>
  );
}
