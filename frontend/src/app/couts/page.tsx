import { Suspense } from "react";
import { CostsView } from "@/components/CostsView";

export default function Page() {
  return (
    <Suspense fallback={<p className="text-zinc-500">Chargement…</p>}>
      <CostsView />
    </Suspense>
  );
}
