import { Suspense } from "react";
import { SettingsView } from "@/components/SettingsView";

export default function Page() {
  return (
    <Suspense fallback={<p className="text-zinc-500">Chargement…</p>}>
      <SettingsView />
    </Suspense>
  );
}
