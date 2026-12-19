import { Suspense } from "react";
import { SharedLinkView } from "@/components/SharedLinkView";

export default function Page() {
  return (
    <Suspense fallback={<p className="text-zinc-500">Chargement…</p>}>
      <SharedLinkView />
    </Suspense>
  );
}
