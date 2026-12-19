import { Suspense } from "react";
import { TriviaPlayer } from "@/components/TriviaPlayer";

export default function Page() {
  return (
    <Suspense fallback={<p className="text-zinc-500">Chargement…</p>}>
      <TriviaPlayer />
    </Suspense>
  );
}
