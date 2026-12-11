import { Suspense } from "react";
import { CourseView } from "@/components/CourseView";

export default function Page() {
  return (
    <Suspense fallback={<p className="text-zinc-500">Chargement…</p>}>
      <CourseView />
    </Suspense>
  );
}
