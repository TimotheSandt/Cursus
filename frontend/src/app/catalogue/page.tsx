import { Suspense } from "react";
import { CatalogView } from "@/components/CatalogView";

export default function Page() {
  return (
    <Suspense fallback={<p className="text-zinc-500">Chargement…</p>}>
      <CatalogView />
    </Suspense>
  );
}
