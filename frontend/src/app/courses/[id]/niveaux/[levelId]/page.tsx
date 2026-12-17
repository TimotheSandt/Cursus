import { Suspense } from "react";
import { LevelView } from "@/components/LevelView";

export default function Page() {
  return (
    <Suspense fallback={<p className="text-zinc-500">Chargement…</p>}>
      <LevelView />
    </Suspense>
  );
}
