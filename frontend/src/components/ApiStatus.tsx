"use client";

import { useEffect, useState } from "react";
import { fetchHealth, type Health } from "@/lib/api";

type State = { kind: "loading" } | { kind: "done"; health: Health | null };

export function ApiStatus() {
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    fetchHealth({ signal: controller.signal }).then((health) => {
      if (!controller.signal.aborted) setState({ kind: "done", health });
    });
    return () => controller.abort();
  }, []);

  if (state.kind === "loading") return <p className="text-zinc-500">Vérification de l&apos;API…</p>;
  const { health } = state;
  return (
    <ul className="text-sm" data-testid="api-status">
      <li>API : {health ? "✅ en ligne" : "❌ injoignable"}</li>
      <li>Base de données : {health?.database ? "✅ connectée" : "❌ indisponible"}</li>
    </ul>
  );
}
