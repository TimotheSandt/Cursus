import { Suspense } from "react";
import { NewCourseView } from "@/components/NewCourseView";

export default function NewCourse() {
  return (
    <Suspense fallback={<p className="text-zinc-500">Chargement…</p>}>
      <NewCourseView />
    </Suspense>
  );
}
