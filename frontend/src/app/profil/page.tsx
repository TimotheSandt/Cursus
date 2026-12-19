import { Suspense } from "react";
import { ProfileView } from "@/components/ProfileView";

export default function Page() {
  return (
    <Suspense fallback={<p className="text-zinc-500">Chargement…</p>}>
      <ProfileView />
    </Suspense>
  );
}
