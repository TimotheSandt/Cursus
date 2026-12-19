import { Suspense } from "react";
import { CardDeckView } from "@/components/CardDeckView";

export default function Page() {
  return (
    <Suspense fallback={<p className="text-zinc-500">Chargement…</p>}>
      <CardDeckView />
    </Suspense>
  );
}
