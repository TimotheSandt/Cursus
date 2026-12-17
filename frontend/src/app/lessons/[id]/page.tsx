import { Suspense } from "react";
import { LessonView } from "@/components/LessonView";

export default function Page() {
  return (
    <Suspense fallback={<p className="text-zinc-500">Chargement…</p>}>
      <LessonView />
    </Suspense>
  );
}
