import { Suspense } from "react";
import { LoginView } from "@/components/LoginView";

export default function Page() {
  return (
    <Suspense fallback={<p className="text-zinc-500">Chargement…</p>}>
      <LoginView />
    </Suspense>
  );
}
