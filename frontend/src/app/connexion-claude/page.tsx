import { Suspense } from "react";
import { ClaudeAccessView } from "@/components/ClaudeAccessView";

export default function Page() {
  return (
    <Suspense fallback={<p className="text-zinc-500">Chargement…</p>}>
      <ClaudeAccessView />
    </Suspense>
  );
}
