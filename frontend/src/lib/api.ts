export type Health = { status: string; database: boolean };

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

type HealthOptions = {
  baseUrl?: string;
  fetchImpl?: typeof fetch;
  signal?: AbortSignal;
  timeoutMs?: number;
};

/** Interroge /api/health. Renvoie null si l'API ne répond pas (erreur, HTTP != 2xx, délai dépassé). */
export async function fetchHealth({
  baseUrl = API_URL,
  fetchImpl = fetch,
  signal,
  timeoutMs = 5000,
}: HealthOptions = {}): Promise<Health | null> {
  const timeout = AbortSignal.timeout(timeoutMs);
  const combined = signal ? AbortSignal.any([signal, timeout]) : timeout;
  try {
    const response = await fetchImpl(`${baseUrl}/api/health`, {
      cache: "no-store",
      signal: combined,
    });
    if (!response.ok) return null;
    return (await response.json()) as Health;
  } catch {
    return null;
  }
}
