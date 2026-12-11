export type Health = { status: string; database: boolean };

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/** Interroge /api/health. Renvoie null si l'API ne répond pas. */
export async function fetchHealth(
  baseUrl: string = API_URL,
  fetchImpl: typeof fetch = fetch,
): Promise<Health | null> {
  try {
    const response = await fetchImpl(`${baseUrl}/api/health`, { cache: "no-store" });
    if (!response.ok) return null;
    return (await response.json()) as Health;
  } catch {
    return null;
  }
}
