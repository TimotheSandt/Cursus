import type { Metadata } from "next";
import { PasswordResetView } from "@/components/PasswordResetView";

// Le jeton est dans l'adresse (après #) : jamais transmis à un autre site.
export const metadata: Metadata = { referrer: "no-referrer" };

export default function Page() {
  return <PasswordResetView />;
}
