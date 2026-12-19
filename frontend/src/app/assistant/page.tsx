import { Suspense } from "react";
import { AssistantView } from "@/components/AssistantView";

export default function Page() {
  return (
    <Suspense fallback={<p className="text-zinc-500">Chargement…</p>}>
      <AssistantView />
    </Suspense>
  );
}
